from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ClassroomParticipant, ClassroomSession, Concept, ExamSession, LearningObjective, Source
from ..schemas import AnswerIn, ClassroomIn, ClassroomJoinIn, SessionIn, SourceIn
from ..services import calibration, classroom, exam, report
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


@router.post("/classrooms", status_code=201)
def create_classroom(body: ClassroomIn, db: Session = Depends(get_db)):
    try:
        if body.source_id is not None:
            created = classroom.create_classroom(
                db, body.source_id, body.question_limit, body.time_limit_seconds
            )
        elif body.questions:
            created = classroom.create_teacher_question_classroom(
                db, body.topic or "", body.notes, body.questions, body.time_limit_seconds
            )
        else:
            source = exam.ingest_source(db, body.topic or "", body.notes)
            created = classroom.create_classroom(
                db, source.id, body.question_limit, body.time_limit_seconds
            )
    except LLMProviderError as error:
        raise _llm_error(error) from error
    except ValueError as error:
        raise HTTPException(404, str(error)) from error
    return classroom.classroom_state(db, created)


@router.post("/classrooms/join", status_code=201)
def join_classroom(body: ClassroomJoinIn, db: Session = Depends(get_db)):
    try:
        joined, participant = classroom.join_classroom(
            db, body.join_code, body.display_name
        )
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return {
        "classroom_id": joined.id,
        "session_id": participant.learner_session_id,
        "display_name": participant.display_name,
        "title": joined.title,
    }


@router.get("/classrooms/{classroom_id}")
def get_classroom(classroom_id: int, db: Session = Depends(get_db)):
    current = db.get(ClassroomSession, classroom_id)
    if current is None:
        raise HTTPException(404, "classroom not found")
    return classroom.classroom_state(db, current)


@router.post("/classrooms/{classroom_id}/questions/next")
def next_classroom_question(classroom_id: int, db: Session = Depends(get_db)):
    current = db.get(ClassroomSession, classroom_id)
    if current is None:
        raise HTTPException(404, "classroom not found")
    try:
        result = classroom.start_next_question(db, current)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    except LLMProviderError as error:
        raise _llm_error(error) from error
    return result


@router.get("/classrooms/{classroom_id}/participants/{session_id}")
def get_student_classroom_state(
    classroom_id: int, session_id: int, db: Session = Depends(get_db)
):
    current = db.get(ClassroomSession, classroom_id)
    if current is None:
        raise HTTPException(404, "classroom not found")
    try:
        return classroom.student_state(db, current, session_id)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.get("/classrooms/{classroom_id}/report")
def get_classroom_report(classroom_id: int, db: Session = Depends(get_db)):
    current = db.get(ClassroomSession, classroom_id)
    if current is None:
        raise HTTPException(404, "classroom not found")
    if current.status != "complete":
        raise HTTPException(409, "classroom report is available after the session ends")
    return classroom.build_classroom_report(db, current)


@router.get("/sessions/{sid}/next")
def next_step(sid: int, db: Session = Depends(get_db)):
    try:
        return exam.next_step(db, _session(db, sid))
    except LLMProviderError as error:
        raise _llm_error(error) from error


@router.post("/sessions/{sid}/answers")
def answer(sid: int, body: AnswerIn, db: Session = Depends(get_db)):
    participant = db.scalar(
        select(ClassroomParticipant).where(
            ClassroomParticipant.learner_session_id == sid
        )
    )
    if participant is not None:
        current = db.get(ClassroomSession, participant.classroom_session_id)
        if current.status != "active" or current.active_question_id != body.question_id:
            raise HTTPException(409, "this classroom question is no longer active")
        if classroom.seconds_remaining(current) <= 0:
            raise HTTPException(409, "the time limit for this question has expired")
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
