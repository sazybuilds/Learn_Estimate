"""Learner-path policy: pure, rule-based, explainable. Every decision returns its reasons."""
from dataclasses import dataclass

from .. import config

MASTERED_AT, MASTERED_UNC = 0.75, 0.15
LOW, REVIEW_AFTER = 0.4, 2


@dataclass
class ObjectiveView:
    objective_id: int
    concept_id: int
    name: str
    chunk_id: int
    mastery: float
    uncertainty: float
    n_attempts: int
    consecutive_low: int


def is_mastered(objective: ObjectiveView) -> bool:
    return (
        objective.n_attempts >= 1
        and objective.mastery >= MASTERED_AT
        and objective.uncertainty <= MASTERED_UNC
    )


def decide_next(objectives: list[ObjectiveView]) -> dict:
    for objective in objectives:
        if objective.consecutive_low >= REVIEW_AFTER:
            return {
                "action": "review",
                "objective_id": objective.objective_id,
                "concept_id": objective.concept_id,
                "chunk_id": objective.chunk_id,
                "reasons": [
                    f"{objective.consecutive_low} low scores in a row on '{objective.name}'",
                    "re-read the highlighted passage before more questions",
                ],
            }
    open_ = [
        objective for objective in objectives
        if not is_mastered(objective)
        and objective.n_attempts < config.MAX_QUESTIONS_PER_OBJECTIVE
    ]
    if not open_:
        return {
            "action": "complete",
            "reasons": ["every learning objective is mastered or has hit its question budget"],
        }
    fresh = [objective for objective in open_ if objective.n_attempts == 0]
    if fresh:
        objective = fresh[0]
        return {
            "action": "question",
            "objective_id": objective.objective_id,
            "concept_id": objective.concept_id,
            "target_difficulty": 0.3,
            "reasons": [
                f"'{objective.name}' not yet assessed; starting easy to establish a baseline"
            ],
        }
    objective = min(open_, key=lambda item: item.mastery - 0.5 * item.uncertainty)
    target = round(max(0.2, min(0.9, objective.mastery + 0.1)), 2)
    return {
        "action": "question",
        "objective_id": objective.objective_id,
        "concept_id": objective.concept_id,
        "target_difficulty": target,
        "reasons": [
            f"'{objective.name}' has the weakest evidence-adjusted mastery "
            f"({objective.mastery:.2f}±{objective.uncertainty:.2f})",
            f"targeting difficulty {target} (just above current mastery)",
        ],
    }
