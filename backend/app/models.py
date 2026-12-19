"""ORM tables. LearningEvent is the core record; everything else derives from it."""
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def now():
    return datetime.now(timezone.utc)


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"), index=True)
    idx: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class Concept(Base):
    """A testable idea. One concept per chunk in the MVP (see MASTER_NOTES: trade-offs)."""
    __tablename__ = "concepts"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"), index=True)
    chunk_id: Mapped[int] = mapped_column(ForeignKey("chunks.id"))
    name: Mapped[str] = mapped_column(String(200))
    keywords: Mapped[list] = mapped_column(JSON)  # deterministic TF-IDF keywords (baseline)


class LearningObjective(Base):
    """A smaller, independently assessable objective within a broader concept."""
    __tablename__ = "learning_objectives"
    __table_args__ = (UniqueConstraint("concept_id", "idx"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), index=True)
    idx: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)
    keywords: Mapped[list] = mapped_column(JSON)


class ExamSession(Base):
    __tablename__ = "exam_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    learner_id: Mapped[str] = mapped_column(String(100), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | complete
    pending_question_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ClassroomSession(Base):
    __tablename__ = "classroom_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"), index=True)
    join_code: Mapped[str] = mapped_column(String(8), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="waiting")  # waiting | active | complete
    question_limit: Mapped[int] = mapped_column(Integer, default=5)
    time_limit_seconds: Mapped[int] = mapped_column(Integer, default=120)
    question_index: Mapped[int] = mapped_column(Integer, default=0)
    active_question_id: Mapped[int | None] = mapped_column(ForeignKey("questions.id"), nullable=True)
    question_started_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ClassroomQuestion(Base):
    __tablename__ = "classroom_questions"
    __table_args__ = (UniqueConstraint("classroom_session_id", "idx"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    classroom_session_id: Mapped[int] = mapped_column(
        ForeignKey("classroom_sessions.id"), index=True
    )
    idx: Mapped[int] = mapped_column(Integer)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), unique=True)


class ClassroomParticipant(Base):
    __tablename__ = "classroom_participants"
    __table_args__ = (
        UniqueConstraint("classroom_session_id", "learner_session_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    classroom_session_id: Mapped[int] = mapped_column(
        ForeignKey("classroom_sessions.id"), index=True
    )
    learner_session_id: Mapped[int] = mapped_column(
        ForeignKey("exam_sessions.id"), unique=True, index=True
    )
    display_name: Mapped[str] = mapped_column(String(100))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Question(Base):
    """Reusable question-bank entry; reuse across sessions is what makes calibration possible."""
    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    llm_difficulty: Mapped[float] = mapped_column(Float)         # what the generator claimed
    calibrated_difficulty: Mapped[float] = mapped_column(Float)  # shrunk toward observed results
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ObjectiveQuestion(Base):
    """Assigns a reusable question to exactly one learning objective."""
    __tablename__ = "objective_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), unique=True, index=True)
    objective_id: Mapped[int] = mapped_column(ForeignKey("learning_objectives.id"), index=True)


class LearningEvent(Base):
    __tablename__ = "learning_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("exam_sessions.id"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), index=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"), index=True)
    chunk_id: Mapped[int] = mapped_column(ForeignKey("chunks.id"))
    answer: Mapped[str] = mapped_column(Text)
    response_ms: Mapped[int] = mapped_column(Integer, default=0)
    expected_difficulty: Mapped[float] = mapped_column(Float)  # calibrated value at answer time
    llm_score: Mapped[float] = mapped_column(Float)
    llm_confidence: Mapped[float] = mapped_column(Float)
    baseline_score: Mapped[float] = mapped_column(Float)
    strengths: Mapped[list] = mapped_column(JSON)
    gaps: Mapped[list] = mapped_column(JSON)
    outcome: Mapped[str] = mapped_column(String(10))  # correct | partial | incorrect
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ConceptState(Base):
    """Running per-(session, concept) state: Beta(alpha, beta) posterior + baseline accumulator."""
    __tablename__ = "concept_states"
    __table_args__ = (UniqueConstraint("session_id", "concept_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("exam_sessions.id"), index=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"))
    alpha: Mapped[float] = mapped_column(Float, default=1.0)
    beta: Mapped[float] = mapped_column(Float, default=1.0)
    n_attempts: Mapped[int] = mapped_column(Integer, default=0)
    baseline_sum: Mapped[float] = mapped_column(Float, default=0.0)
    consecutive_low: Mapped[int] = mapped_column(Integer, default=0)


class ObjectiveState(Base):
    """Per-session mastery and keyword-baseline state for one learning objective."""
    __tablename__ = "objective_states"
    __table_args__ = (UniqueConstraint("session_id", "objective_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("exam_sessions.id"), index=True)
    objective_id: Mapped[int] = mapped_column(ForeignKey("learning_objectives.id"), index=True)
    alpha: Mapped[float] = mapped_column(Float, default=1.0)
    beta: Mapped[float] = mapped_column(Float, default=1.0)
    n_attempts: Mapped[int] = mapped_column(Integer, default=0)
    baseline_sum: Mapped[float] = mapped_column(Float, default=0.0)
    consecutive_low: Mapped[int] = mapped_column(Integer, default=0)


class ObjectiveResult(Base):
    """Links an immutable learning event to the objective targeted by its question."""
    __tablename__ = "objective_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("learning_events.id"), unique=True, index=True)
    objective_id: Mapped[int] = mapped_column(ForeignKey("learning_objectives.id"), index=True)


class MasterySnapshot(Base):
    """Append-only history after every event; powers the side-by-side chart."""
    __tablename__ = "mastery_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("exam_sessions.id"), index=True)
    concept_id: Mapped[int] = mapped_column(ForeignKey("concepts.id"))
    event_id: Mapped[int] = mapped_column(ForeignKey("learning_events.id"))
    llm_mastery: Mapped[float] = mapped_column(Float)
    baseline_mastery: Mapped[float] = mapped_column(Float)
    uncertainty: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
