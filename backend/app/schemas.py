from pydantic import BaseModel, Field


class SourceIn(BaseModel):
    title: str = Field(max_length=200)
    text: str = Field(min_length=50, max_length=200_000)


class SessionIn(BaseModel):
    source_id: int
    learner_id: str = Field(max_length=100)


class AnswerIn(BaseModel):
    question_id: int
    answer: str = Field(min_length=1, max_length=5000)
    response_ms: int = Field(default=0, ge=0)
