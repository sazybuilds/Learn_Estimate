"""Orchestration: ingest sources, run the exam loop. Routers stay thin; logic lives here."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..models import (Chunk, Concept, ConceptState, ExamSession, LearningEvent, MasterySnapshot,
                      Question, Source)
from . import calibration, mastery, path
from .baseline import keyword_coverage, top_keywords
from .chunking import chunk_text
from .llm import get_provider


def ingest_source(db: Session, title: str, text: str) -> Source:
    src = Source(title=title, text=text)
    db.add(src)
    db.flush()
    texts = chunk_text(text, config.CHUNK_MAX_CHARS)
    chunks = [Chunk(source_id=src.id, idx=i, text=t) for i, t in enumerate(texts)]
    db.add_all(chunks)
    db.flush()
    names = {d["chunk_index"]: d["name"] for d in get_provider().extract_concepts(texts)}
    for i, ch in enumerate(chunks):
        db.add(Concept(source_id=src.id, chunk_id=ch.id, name=names.get(i, f"Concept {i + 1}"),
                       keywords=top_keywords(ch.text, texts, config.KEYWORDS_PER_CONCEPT)))
    db.commit()
    return src


def start_session(db: Session, source_id: int, learner_id: str) -> ExamSession:
    s = ExamSession(source_id=source_id, learner_id=learner_id)
    db.add(s)
    db.flush()
    for c in db.scalars(select(Concept).where(Concept.source_id == source_id)):
        db.add(ConceptState(session_id=s.id, concept_id=c.id))
    db.commit()
    return s


def _views(db: Session, session: ExamSession) -> list[path.ConceptView]:
    rows = db.execute(select(Concept, ConceptState).join(ConceptState, ConceptState.concept_id == Concept.id)
                      .where(ConceptState.session_id == session.id).order_by(Concept.id)).all()
    return [path.ConceptView(c.id, c.name, c.chunk_id, mastery.mean(s.alpha, s.beta),
                             mastery.uncertainty(s.alpha, s.beta), s.n_attempts, s.consecutive_low)
            for c, s in rows]


def _question_for(db: Session, session: ExamSession, concept: Concept, target: float) -> Question:
    """Reuse a banked question near the target difficulty (not yet asked this session); else generate."""
    asked = set(db.scalars(select(LearningEvent.question_id).where(LearningEvent.session_id == session.id)))
    for q in db.scalars(select(Question).where(Question.concept_id == concept.id).order_by(Question.id)):
        if q.id not in asked and abs(q.calibrated_difficulty - target) <= 0.15:
            return q
    chunk = db.get(Chunk, concept.chunk_id)
    g = get_provider().generate_question(concept.name, chunk.text, target)
    q = Question(concept_id=concept.id, text=g["text"], llm_difficulty=g["difficulty"],
                 calibrated_difficulty=g["difficulty"])
    db.add(q)
    db.flush()
    return q


def next_step(db: Session, session: ExamSession) -> dict:
    if session.status == "complete":
        return {"action": "complete", "reasons": ["session already complete"]}
    if session.pending_question_id:  # idempotent: don't generate a second question
        q = db.get(Question, session.pending_question_id)
        return {"action": "question", "question_id": q.id, "text": q.text, "concept_id": q.concept_id,
                "reasons": ["unanswered question still pending"]}
    d = path.decide_next(_views(db, session))
    if d["action"] == "complete":
        session.status = "complete"
    elif d["action"] == "review":
        st = db.scalar(select(ConceptState).where(ConceptState.session_id == session.id,
                                                  ConceptState.concept_id == d["concept_id"]))
        st.consecutive_low = 0  # avoid review loops
        d["passage"] = db.get(Chunk, d["chunk_id"]).text
    else:
        concept = db.get(Concept, d["concept_id"])
        q = _question_for(db, session, concept, d["target_difficulty"])
        session.pending_question_id = q.id
        d.update(question_id=q.id, text=q.text)
    db.commit()
    return d


def submit_answer(db: Session, session: ExamSession, question_id: int, answer: str, response_ms: int) -> LearningEvent:
    if session.pending_question_id != question_id:
        raise ValueError("question is not the pending question for this session")
    q = db.get(Question, question_id)
    concept = db.get(Concept, q.concept_id)
    chunk = db.get(Chunk, concept.chunk_id)
    ev_llm = get_provider().evaluate(q.text, answer, chunk.text)          # engine 1
    base = keyword_coverage(answer, concept.keywords)                      # engine 2
    st = db.scalar(select(ConceptState).where(ConceptState.session_id == session.id,
                                              ConceptState.concept_id == concept.id))
    ev = LearningEvent(session_id=session.id, question_id=q.id, concept_id=concept.id, chunk_id=chunk.id,
                       answer=answer, response_ms=response_ms, expected_difficulty=q.calibrated_difficulty,
                       llm_score=ev_llm["score"], llm_confidence=ev_llm["confidence"], baseline_score=base,
                       strengths=ev_llm["strengths"], gaps=ev_llm["gaps"], outcome=mastery.outcome(ev_llm["score"]))
    db.add(ev)
    db.flush()
    st.alpha, st.beta = mastery.update(st.alpha, st.beta, ev.llm_score, q.calibrated_difficulty)
    st.n_attempts += 1
    st.baseline_sum += base
    st.consecutive_low = st.consecutive_low + 1 if ev.llm_score < path.LOW else 0
    db.add(MasterySnapshot(session_id=session.id, concept_id=concept.id, event_id=ev.id,
                           llm_mastery=mastery.mean(st.alpha, st.beta),
                           baseline_mastery=st.baseline_sum / st.n_attempts,
                           uncertainty=mastery.uncertainty(st.alpha, st.beta)))
    calibration.recalibrate(db, q)  # uses the event just flushed
    session.pending_question_id = None
    db.commit()
    return ev
