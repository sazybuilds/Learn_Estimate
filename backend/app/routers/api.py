from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Concept, ExamSession, LearningObjective, Source
from ..schemas import AnswerIn, SessionIn, SourceIn
from ..services import calibration, exam, report
from ..services.llm import LLMConfigurationError, LLMProviderError

router = APIRouter()


def _llm_error(error: LLMProviderError) -> HTTPException:
    status_code = 503 if isinstance(error, LLMConfigurationError) else 502
    return HTTPException(status_code, f"LLM provider could not complete the request: {error}")


def _session(db: Session, sid: int) -> ExamSession:
    s = db.get(ExamSession, sid)
    if not s:
        raise HTTPException(404, "session not found")
    return s


@router.post("/sources", status_code=201)
def create_source(body: SourceIn, db: Session = Depends(get_db)):
    try:
        src = exam.ingest_source(db, body.title, body.text)
    except LLMProviderError as error:
        raise _llm_error(error) from error
    cs = db.scalars(select(Concept).where(Concept.source_id == src.id)).all()
    objective_counts = dict(db.execute(
        select(LearningObjective.concept_id, func.count(LearningObjective.id))
        .where(LearningObjective.concept_id.in_([concept.id for concept in cs]))
        .group_by(LearningObjective.concept_id)
    ).all()) if cs else {}
    concepts = []
    for concept in cs:
        concepts.append({
            "id": concept.id,
            "name": concept.name,
            "keywords": concept.keywords,
            "objective_count": objective_counts[concept.id],
        })
    return {"source_id": src.id, "concepts": concepts}


@router.post("/sessions", status_code=201)
def create_session(body: SessionIn, db: Session = Depends(get_db)):
    if not db.get(Source, body.source_id):
        raise HTTPException(404, "source not found")
    return {"session_id": exam.start_session(db, body.source_id, body.learner_id).id}


@router.get("/sessions/{sid}/next")
def next_step(sid: int, db: Session = Depends(get_db)):
    try:
        return exam.next_step(db, _session(db, sid))
    except LLMProviderError as error:
        raise _llm_error(error) from error


@router.post("/sessions/{sid}/answers")
def answer(sid: int, body: AnswerIn, db: Session = Depends(get_db)):
    try:
        ev = exam.submit_answer(db, _session(db, sid), body.question_id, body.answer, body.response_ms)
    except ValueError as e:
        raise HTTPException(409, str(e))
    except LLMProviderError as error:
        raise _llm_error(error) from error
    return {"event_id": ev.id, "outcome": ev.outcome, "llm_score": ev.llm_score, "llm_confidence": ev.llm_confidence,
            "baseline_score": ev.baseline_score, "strengths": ev.strengths, "gaps": ev.gaps}


@router.get("/sessions/{sid}/report")
def get_report(sid: int, db: Session = Depends(get_db)):
    return report.build(db, _session(db, sid))


@router.get("/calibration/report")
def calibration_report(db: Session = Depends(get_db)):
    return calibration.report(db)
