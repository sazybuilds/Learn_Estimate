import secrets
import time
from collections import defaultdict
from math import ceil

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Chunk,
    ClassroomQuestion,
    ClassroomParticipant,
    ClassroomSession,
    Concept,
    ExamSession,
    LearningEvent,
    LearningObjective,
    ObjectiveQuestion,
    Question,
    Source,
)
from . import exam, report
from .baseline import top_keywords
from .llm import get_provider

_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _new_join_code(db: Session) -> str:
    for _ in range(10):
        code = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))
        if db.scalar(select(ClassroomSession.id).where(ClassroomSession.join_code == code)) is None:
            return code
    raise RuntimeError("Could not allocate a unique classroom join code.")


def create_classroom(
    db: Session,
    source_id: int,
    question_limit: int,
    time_limit_seconds: int,
) -> ClassroomSession:
    source = db.get(Source, source_id)
    if source is None:
        raise ValueError("source not found")
    classroom = ClassroomSession(
        source_id=source_id,
        join_code=_new_join_code(db),
        title=source.title,
        question_limit=question_limit,
        time_limit_seconds=time_limit_seconds,
    )
    db.add(classroom)
    db.commit()
    return classroom


def create_teacher_question_classroom(
    db: Session,
    topic: str,
    notes: str,
    questions: list[str],
    time_limit_seconds: int,
) -> ClassroomSession:
    topic = topic.strip()
    notes = notes.strip()
    questions = [question.strip() for question in questions]
    if not topic or not questions or any(not question for question in questions):
        raise ValueError("a topic and at least one teacher-written question are required")

    source = Source(title=topic, text=notes)
    db.add(source)
    db.flush()
    reference = notes or topic
    chunk = Chunk(source_id=source.id, idx=0, text=reference)
    db.add(chunk)
    db.flush()
    concept = Concept(
        source_id=source.id,
        chunk_id=chunk.id,
        name=topic,
        keywords=top_keywords(reference, [reference]),
    )
    db.add(concept)
    db.flush()

    classroom = ClassroomSession(
        source_id=source.id,
        join_code=_new_join_code(db),
        title=topic,
        question_limit=len(questions),
        time_limit_seconds=time_limit_seconds,
    )
    db.add(classroom)
    db.flush()

    for index, text in enumerate(questions):
        objective = LearningObjective(
            concept_id=concept.id,
            idx=index,
            name=text[:200],
            text=reference,
            keywords=top_keywords(text, [text]),
        )
        db.add(objective)
        db.flush()
        question = Question(
            concept_id=concept.id,
            text=text,
            llm_difficulty=0.5,
            calibrated_difficulty=0.5,
        )
        db.add(question)
        db.flush()
        db.add_all(
            [
                ObjectiveQuestion(question_id=question.id, objective_id=objective.id),
                ClassroomQuestion(
                    classroom_session_id=classroom.id,
                    idx=index,
                    question_id=question.id,
                ),
            ]
        )

    db.commit()
    return classroom


def join_classroom(db: Session, join_code: str, display_name: str) -> tuple[ClassroomSession, ClassroomParticipant]:
    classroom = db.scalar(
        select(ClassroomSession).where(ClassroomSession.join_code == join_code.strip().upper())
    )
    if classroom is None:
        raise LookupError("classroom not found")
    if classroom.status == "complete":
        raise ValueError("This classroom session has ended.")
    if not display_name.strip():
        raise ValueError("display name cannot be blank")

    learner_session = exam.start_session(db, classroom.source_id, display_name.strip())
    if classroom.status == "active" and classroom.active_question_id is not None:
        learner_session.pending_question_id = classroom.active_question_id
    participant = ClassroomParticipant(
        classroom_session_id=classroom.id,
        learner_session_id=learner_session.id,
        display_name=display_name.strip(),
    )
    db.add(participant)
    db.commit()
    return classroom, participant


def _participants(db: Session, classroom_id: int) -> list[ClassroomParticipant]:
    return list(
        db.scalars(
            select(ClassroomParticipant)
            .where(ClassroomParticipant.classroom_session_id == classroom_id)
            .order_by(ClassroomParticipant.joined_at, ClassroomParticipant.id)
        )
    )


def seconds_remaining(classroom: ClassroomSession) -> int:
    if classroom.status != "active" or classroom.question_started_at is None:
        return 0
    elapsed = time.time() - classroom.question_started_at
    return max(0, ceil(classroom.time_limit_seconds - elapsed))


def classroom_state(db: Session, classroom: ClassroomSession) -> dict:
    participants = _participants(db, classroom.id)
    active_question = None
    submitted_session_ids: set[int] = set()
    if classroom.active_question_id is not None:
        question = db.get(Question, classroom.active_question_id)
        active_question = {
            "question_id": question.id,
            "text": question.text,
            "number": classroom.question_index,
        }
        learner_session_ids = [item.learner_session_id for item in participants]
        if learner_session_ids:
            submitted_session_ids = set(
                db.scalars(
                    select(LearningEvent.session_id).where(
                        LearningEvent.session_id.in_(learner_session_ids),
                        LearningEvent.question_id == question.id,
                    )
                )
            )
    return {
        "classroom_id": classroom.id,
        "join_code": classroom.join_code,
        "title": classroom.title,
        "status": classroom.status,
        "question_limit": classroom.question_limit,
        "question_index": classroom.question_index,
        "time_limit_seconds": classroom.time_limit_seconds,
        "seconds_remaining": seconds_remaining(classroom),
        "active_question": active_question,
        "participant_count": len(participants),
        "submitted_count": len(submitted_session_ids),
        "participants": [
            {
                "session_id": participant.learner_session_id,
                "display_name": participant.display_name,
                "has_submitted": participant.learner_session_id in submitted_session_ids,
            }
            for participant in participants
        ],
    }


def start_next_question(db: Session, classroom: ClassroomSession) -> dict:
    participants = _participants(db, classroom.id)
    if not participants:
        raise ValueError("At least one student must join before starting the first question.")

    if classroom.status == "complete":
        return {"status": "complete"}

    if classroom.status == "active" and seconds_remaining(classroom) > 0:
        learner_session_ids = [item.learner_session_id for item in participants]
        unanswered = list(
            db.scalars(
                select(ExamSession.id).where(
                    ExamSession.id.in_(learner_session_ids),
                    ExamSession.pending_question_id == classroom.active_question_id,
                )
            )
        )
        if unanswered:
            raise ValueError("The current question is still open; wait for answers or the timer to expire.")

    if classroom.question_index >= classroom.question_limit:
        classroom.status = "complete"
        classroom.active_question_id = None
        classroom.question_started_at = None
        for participant in participants:
            learner_session = db.get(ExamSession, participant.learner_session_id)
            learner_session.status = "complete"
        db.commit()
        return {"status": "complete"}

    teacher_question = db.scalar(
        select(ClassroomQuestion).where(
            ClassroomQuestion.classroom_session_id == classroom.id,
            ClassroomQuestion.idx == classroom.question_index,
        )
    )
    if teacher_question is not None:
        question = db.get(Question, teacher_question.question_id)
    else:
        objectives = db.execute(
            select(LearningObjective, Concept)
            .join(Concept, Concept.id == LearningObjective.concept_id)
            .where(Concept.source_id == classroom.source_id)
            .order_by(Concept.id, LearningObjective.idx)
        ).all()
        if not objectives:
            raise ValueError("The lesson source has no assessable learning objectives.")
        objective, concept = objectives[classroom.question_index % len(objectives)]
        generated = get_provider().generate_question(concept.name, objective.text, 0.55)
        question = Question(
            concept_id=concept.id,
            text=generated["text"],
            llm_difficulty=generated["difficulty"],
            calibrated_difficulty=generated["difficulty"],
        )
        db.add(question)
        db.flush()
        db.add(ObjectiveQuestion(question_id=question.id, objective_id=objective.id))

    classroom.status = "active"
    classroom.question_index += 1
    classroom.active_question_id = question.id
    classroom.question_started_at = time.time()
    for participant in participants:
        learner_session = db.get(ExamSession, participant.learner_session_id)
        learner_session.pending_question_id = question.id
    db.commit()
    return {
        "status": "active",
        "question_id": question.id,
        "number": classroom.question_index,
        "text": question.text,
        "time_limit_seconds": classroom.time_limit_seconds,
    }


def student_state(db: Session, classroom: ClassroomSession, learner_session_id: int) -> dict:
    participant = db.scalar(
        select(ClassroomParticipant).where(
            ClassroomParticipant.classroom_session_id == classroom.id,
            ClassroomParticipant.learner_session_id == learner_session_id,
        )
    )
    if participant is None:
        raise LookupError("student is not a participant in this classroom")
    active_question = None
    has_submitted = False
    if classroom.status == "active" and classroom.active_question_id is not None:
        question = db.get(Question, classroom.active_question_id)
        active_question = {
            "question_id": question.id,
            "text": question.text,
            "number": classroom.question_index,
        }
        has_submitted = db.scalar(
            select(LearningEvent.id).where(
                LearningEvent.session_id == learner_session_id,
                LearningEvent.question_id == question.id,
            )
        ) is not None
    return {
        "classroom_id": classroom.id,
        "title": classroom.title,
        "status": classroom.status,
        "question_limit": classroom.question_limit,
        "time_limit_seconds": classroom.time_limit_seconds,
        "seconds_remaining": seconds_remaining(classroom),
        "active_question": active_question,
        "has_submitted": has_submitted,
    }


def build_classroom_report(db: Session, classroom: ClassroomSession) -> dict:
    participants = _participants(db, classroom.id)
    participant_reports = []
    gaps_by_student: dict[str, set[int]] = defaultdict(set)
    learner_session_ids = [participant.learner_session_id for participant in participants]
    for participant in participants:
        learner_session = db.get(ExamSession, participant.learner_session_id)
        participant_reports.append(
            {
                "display_name": participant.display_name,
                "report": report.build(db, learner_session),
            }
        )
    if learner_session_ids:
        events = db.scalars(
            select(LearningEvent).where(LearningEvent.session_id.in_(learner_session_ids))
        )
        for event in events:
            for gap in set(event.gaps):
                gaps_by_student[gap].add(event.session_id)
    recurring_gaps = sorted(
        (
            {"gap": gap, "student_count": len(student_ids)}
            for gap, student_ids in gaps_by_student.items()
            if len(student_ids) >= 2
        ),
        key=lambda item: (-item["student_count"], item["gap"]),
    )
    return {
        "classroom_id": classroom.id,
        "title": classroom.title,
        "join_code": classroom.join_code,
        "student_count": len(participants),
        "participants": participant_reports,
        "recurring_gaps": recurring_gaps,
    }
