"""Learner-path policy: pure, rule-based, explainable. Every decision returns its reasons."""
from dataclasses import dataclass

from .. import config

MASTERED_AT, MASTERED_UNC = 0.75, 0.15
LOW, REVIEW_AFTER = 0.4, 2


@dataclass
class ConceptView:
    concept_id: int
    name: str
    chunk_id: int
    mastery: float
    uncertainty: float
    n_attempts: int
    consecutive_low: int


def is_mastered(c: ConceptView) -> bool:
    return c.n_attempts >= 1 and c.mastery >= MASTERED_AT and c.uncertainty <= MASTERED_UNC


def decide_next(concepts: list[ConceptView]) -> dict:
    for c in concepts:
        if c.consecutive_low >= REVIEW_AFTER:
            return {"action": "review", "concept_id": c.concept_id, "chunk_id": c.chunk_id,
                    "reasons": [f"{c.consecutive_low} low scores in a row on '{c.name}'",
                                "re-read the highlighted passage before more questions"]}
    open_ = [c for c in concepts if not is_mastered(c) and c.n_attempts < config.MAX_QUESTIONS_PER_CONCEPT]
    if not open_:
        return {"action": "complete", "reasons": ["every concept is mastered or has hit its question budget"]}
    fresh = [c for c in open_ if c.n_attempts == 0]
    if fresh:
        c = fresh[0]
        return {"action": "question", "concept_id": c.concept_id, "target_difficulty": 0.3,
                "reasons": [f"'{c.name}' not yet assessed; starting easy to establish a baseline"]}
    c = min(open_, key=lambda x: x.mastery - 0.5 * x.uncertainty)
    target = round(max(0.2, min(0.9, c.mastery + 0.1)), 2)
    return {"action": "question", "concept_id": c.concept_id, "target_difficulty": target,
            "reasons": [f"'{c.name}' has the weakest evidence-adjusted mastery ({c.mastery:.2f}±{c.uncertainty:.2f})",
                        f"targeting difficulty {target} (just above current mastery)"]}
