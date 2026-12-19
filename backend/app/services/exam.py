"""Orchestration: ingest sources, run the exam loop. Routers stay thin; logic lives here."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..models import (
    Chunk,
    Concept,
    ConceptState,
    ExamSession,
    LearningEvent,
    LearningObjective,
    MasterySnapshot,
    ObjectiveQuestion,
    ObjectiveResult,
    ObjectiveState,
    Question,
    Source,
)
from . import calibration, mastery, path
from .baseline import keyword_coverage, top_keywords
from .chunking import chunk_text, learning_objectives
from .llm import get_provider


def _create_objectives(db: Session, concept: Concept) -> list[LearningObjective]:
    chunk = db.get(Chunk, concept.chunk_id)
    passages = learning_objectives(chunk.text)
    objectives = []
    for index, passage in enumerate(passages):
        objective = LearningObjective(
            concept_id=concept.id,
            idx=index,
            name=f"{concept.name[:180]} — objective {index + 1}",
            text=passage,
            keywords=top_keywords(passage, [chunk.text], config.KEYWORDS_PER_CONCEPT),
        )
        db.add(objective)
        objectives.append(objective)
    db.flush()
    return objectives


def _objectives_for(db: Session, concept: Concept) -> list[LearningObjective]:
    objectives = list(db.scalars(
        select(LearningObjective)
        .where(LearningObjective.concept_id == concept.id)
        .order_by(LearningObjective.idx)
    ))
    return objectives or _create_objectives(db, concept)


def _ensure_objective_states(db: Session, session: ExamSession) -> None:
    concepts = list(db.scalars(select(Concept).where(Concept.source_id == session.source_id)))
    concept_ids = [concept.id for concept in concepts]
    objectives = list(db.scalars(
        select(LearningObjective)
        .where(LearningObjective.concept_id.in_(concept_ids))
        .order_by(LearningObjective.concept_id, LearningObjective.idx)
    )) if concept_ids else []
    objectives_by_concept: dict[int, list[LearningObjective]] = {}
    for objective in objectives:
        objectives_by_concept.setdefault(objective.concept_id, []).append(objective)
    for concept in concepts:
        if concept.id not in objectives_by_concept:
            objectives_by_concept[concept.id] = _create_objectives(db, concept)
    objective_ids = [
        objective.id
        for concept_objectives in objectives_by_concept.values()
        for objective in concept_objectives
    ]
    existing_states = set(db.scalars(
        select(ObjectiveState.objective_id).where(
            ObjectiveState.session_id == session.id,
            ObjectiveState.objective_id.in_(objective_ids),
        )
    )) if objective_ids else set()
    for objective_id in objective_ids:
        if objective_id not in existing_states:
            db.add(ObjectiveState(session_id=session.id, objective_id=objective_id))
    db.flush()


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
        concept = Concept(
            source_id=src.id,
            chunk_id=ch.id,
            name=names.get(i, f"Concept {i + 1}"),
            keywords=top_keywords(ch.text, texts, config.KEYWORDS_PER_CONCEPT),
        )
        db.add(concept)
        db.flush()
        _create_objectives(db, concept)
    db.commit()
    return src


def start_session(db: Session, source_id: int, learner_id: str) -> ExamSession:
    s = ExamSession(source_id=source_id, learner_id=learner_id)
    db.add(s)
    db.flush()
    for concept in db.scalars(select(Concept).where(Concept.source_id == source_id)):
        db.add(ConceptState(session_id=s.id, concept_id=concept.id))
    _ensure_objective_states(db, s)
    db.commit()
    return s


def _views(db: Session, session: ExamSession) -> list[path.ObjectiveView]:
    rows = db.execute(
        select(LearningObjective, ObjectiveState, Concept)
        .join(ObjectiveState, ObjectiveState.objective_id == LearningObjective.id)
        .join(Concept, Concept.id == LearningObjective.concept_id)
        .where(ObjectiveState.session_id == session.id)
        .order_by(Concept.id, LearningObjective.idx)
    ).all()
    return [
        path.ObjectiveView(
            objective_id=objective.id,
            concept_id=concept.id,
            name=objective.name,
            chunk_id=concept.chunk_id,
            mastery=mastery.mean(state.alpha, state.beta),
            uncertainty=mastery.uncertainty(state.alpha, state.beta),
            n_attempts=state.n_attempts,
            consecutive_low=state.consecutive_low,
        )
        for objective, state, concept in rows
    ]


def _question_for(
    db: Session,
    session: ExamSession,
    concept: Concept,
    objective: LearningObjective,
    target: float,
) -> Question:
    """Reuse an unasked question for this objective near the target difficulty; else generate."""
    asked = set(db.scalars(select(LearningEvent.question_id).where(LearningEvent.session_id == session.id)))
    questions = db.scalars(
        select(Question)
        .join(ObjectiveQuestion, ObjectiveQuestion.question_id == Question.id)
        .where(ObjectiveQuestion.objective_id == objective.id)
        .order_by(Question.id)
    )
    for q in questions:
        if q.id not in asked and abs(q.calibrated_difficulty - target) <= 0.15:
            return q
    g = get_provider().generate_question(concept.name, objective.text, target)
    q = Question(concept_id=concept.id, text=g["text"], llm_difficulty=g["difficulty"],
                 calibrated_difficulty=g["difficulty"])
    db.add(q)
    db.flush()
    db.add(ObjectiveQuestion(question_id=q.id, objective_id=objective.id))
    db.flush()
    return q


def next_step(db: Session, session: ExamSession) -> dict:
    if session.status == "complete":
        return {"action": "complete", "reasons": ["session already complete"]}
    _ensure_objective_states(db, session)
    if session.pending_question_id:  # idempotent: don't generate a second question
        q = db.get(Question, session.pending_question_id)
        assignment = db.scalar(
            select(ObjectiveQuestion).where(ObjectiveQuestion.question_id == q.id)
        )
        if assignment is None:
            concept = db.get(Concept, q.concept_id)
            objective = _objectives_for(db, concept)[0]
            assignment = ObjectiveQuestion(question_id=q.id, objective_id=objective.id)
            db.add(assignment)
            db.flush()
        objective = db.get(LearningObjective, assignment.objective_id)
        db.commit()
        return {
            "action": "question",
            "question_id": q.id,
            "text": q.text,
            "concept_id": q.concept_id,
            "objective_id": objective.id,
            "objective_name": objective.name,
            "objective_text": objective.text,
            "reasons": ["unanswered question still pending"],
        }
    d = path.decide_next(_views(db, session))
    if d["action"] == "complete":
        session.status = "complete"
    elif d["action"] == "review":
        st = db.scalar(
            select(ObjectiveState).where(
                ObjectiveState.session_id == session.id,
                ObjectiveState.objective_id == d["objective_id"],
            )
        )
        st.consecutive_low = 0  # avoid review loops
        d["passage"] = db.get(Chunk, d["chunk_id"]).text
        objective = db.get(LearningObjective, d["objective_id"])
        d["objective_name"] = objective.name
        d["objective_text"] = objective.text
    else:
        concept = db.get(Concept, d["concept_id"])
        objective = db.get(LearningObjective, d["objective_id"])
        q = _question_for(db, session, concept, objective, d["target_difficulty"])
        session.pending_question_id = q.id
        d.update(
            question_id=q.id,
            text=q.text,
            objective_name=objective.name,
            objective_text=objective.text,
        )
    db.commit()
    return d


def submit_answer(db: Session, session: ExamSession, question_id: int, answer: str, response_ms: int) -> LearningEvent:
    if session.pending_question_id != question_id:
        raise ValueError("question is not the pending question for this session")
    q = db.get(Question, question_id)
    concept = db.get(Concept, q.concept_id)
    chunk = db.get(Chunk, concept.chunk_id)
    assignment = db.scalar(
        select(ObjectiveQuestion).where(ObjectiveQuestion.question_id == q.id)
    )
    if assignment is None:
        raise ValueError("question has no learning objective")
    objective = db.get(LearningObjective, assignment.objective_id)
    source = db.get(Source, session.source_id)
    reference_provided = bool(source and source.text.strip())
    grading_context = objective.text if reference_provided else (source.title if source else "")
    ev_llm = get_provider().evaluate(
        q.text,
        answer,
        grading_context,
        reference_provided=reference_provided,
    )
    base = keyword_coverage(answer, objective.keywords)
    st = db.scalar(select(ConceptState).where(ConceptState.session_id == session.id,
                                              ConceptState.concept_id == concept.id))
    objective_state = db.scalar(
        select(ObjectiveState).where(
            ObjectiveState.session_id == session.id,
            ObjectiveState.objective_id == objective.id,
        )
    )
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
    objective_state.alpha, objective_state.beta = mastery.update(
        objective_state.alpha, objective_state.beta, ev.llm_score, q.calibrated_difficulty
    )
    objective_state.n_attempts += 1
    objective_state.baseline_sum += base
    objective_state.consecutive_low = (
        objective_state.consecutive_low + 1 if ev.llm_score < path.LOW else 0
    )
    db.add(ObjectiveResult(
        event_id=ev.id,
        objective_id=objective.id,
    ))
    db.add(MasterySnapshot(session_id=session.id, concept_id=concept.id, event_id=ev.id,
                           llm_mastery=mastery.mean(st.alpha, st.beta),
                           baseline_mastery=st.baseline_sum / st.n_attempts,
                           uncertainty=mastery.uncertainty(st.alpha, st.beta)))
    calibration.recalibrate(db, q)  # uses the event just flushed
    session.pending_question_id = None
    db.commit()
    return ev
