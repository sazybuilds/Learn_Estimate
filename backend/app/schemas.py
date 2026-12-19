from pydantic import BaseModel, Field, field_validator, model_validator


class SourceIn(BaseModel):
    title: str = Field(max_length=200)
    text: str = Field(min_length=50, max_length=200_000)


class SessionIn(BaseModel):
    source_id: int
    learner_id: str = Field(max_length=100)


class ClassroomIn(BaseModel):
    source_id: int | None = None
    topic: str | None = Field(default=None, max_length=200)
    notes: str = Field(default="", max_length=200_000)
    questions: list[str] = Field(default_factory=list, max_length=5)
    question_limit: int = Field(default=5, ge=1, le=5)
    time_limit_seconds: int = Field(default=120, ge=30, le=300)

    @field_validator("questions")
    @classmethod
    def validate_questions(cls, questions: list[str]) -> list[str]:
        if any(not question.strip() or len(question) > 1000 for question in questions):
            raise ValueError("questions must be non-empty and at most 1000 characters")
        return questions

    @model_validator(mode="after")
    def validate_classroom_setup(self):
        if self.source_id is not None:
            return self
        if not self.topic or not self.topic.strip():
            raise ValueError("topic is required")
        if not self.questions and len(self.notes.strip()) < 50:
            raise ValueError(
                "at least 50 characters of lesson notes are required when generating questions"
            )
        return self


class ClassroomJoinIn(BaseModel):
    join_code: str = Field(min_length=4, max_length=8)
    display_name: str = Field(min_length=1, max_length=100)


class AnswerIn(BaseModel):
    question_id: int
    answer: str = Field(min_length=1, max_length=5000)
    response_ms: int = Field(default=0, ge=0)
