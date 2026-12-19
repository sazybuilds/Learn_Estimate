"""Metrics for the small human-labelled answer set used to compare both scorers."""
from math import fsum, sqrt
from typing import Protocol

from pydantic import BaseModel, Field, TypeAdapter

from .baseline import keyword_coverage, top_keywords


class EvaluationCase(BaseModel):
    source_text: str = Field(min_length=1)
    question: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    human_score: float = Field(ge=0, le=1)


class ScoringProvider(Protocol):
    name: str

    def evaluate(
        self,
        question: str,
        answer: str,
        source_text: str,
        reference_provided: bool = True,
    ) -> dict: ...


def mean_absolute_error(predictions: list[float], labels: list[float]) -> float:
    if not predictions or len(predictions) != len(labels):
        raise ValueError("predictions and labels must have the same non-zero length")
    return fsum(abs(prediction - label) for prediction, label in zip(predictions, labels)) / len(labels)


def correlation(predictions: list[float], labels: list[float]) -> float | None:
    if len(predictions) != len(labels) or len(labels) < 2:
        return None
    prediction_mean = fsum(predictions) / len(predictions)
    label_mean = fsum(labels) / len(labels)
    prediction_deltas = [value - prediction_mean for value in predictions]
    label_deltas = [value - label_mean for value in labels]
    denominator = sqrt(fsum(value**2 for value in prediction_deltas) * fsum(value**2 for value in label_deltas))
    if denominator == 0:
        return None
    return fsum(a * b for a, b in zip(prediction_deltas, label_deltas)) / denominator


def evaluate_cases(cases: list[EvaluationCase], provider: ScoringProvider) -> dict:
    if not cases:
        raise ValueError("the evaluation dataset must contain at least one case")

    labels = [case.human_score for case in cases]
    llm_scores = []
    baseline_scores = []
    for case in cases:
        result = provider.evaluate(case.question, case.answer, case.source_text)
        llm_scores.append(result["score"])
        baseline_scores.append(keyword_coverage(
            case.answer,
            top_keywords(case.source_text, [case.source_text]),
        ))

    return {
        "provider": provider.name,
        "cases": len(cases),
        "llm": {
            "mae": mean_absolute_error(llm_scores, labels),
            "correlation": correlation(llm_scores, labels),
        },
        "baseline": {
            "mae": mean_absolute_error(baseline_scores, labels),
            "correlation": correlation(baseline_scores, labels),
        },
    }


def load_cases(text: str) -> list[EvaluationCase]:
    return TypeAdapter(list[EvaluationCase]).validate_json(text)
