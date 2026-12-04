"""Calibration: shrink each question's claimed difficulty toward its observed difficulty.

calibrated = (K * llm_difficulty + n * observed) / (K + n), observed = 1 - mean(llm_score).
Caveat (documented): observed difficulty is confounded by who attempted the question.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config
from ..models import LearningEvent, Question


def shrink(llm_difficulty: float, scores: list[float], k: float | None = None) -> float:
    k = config.CALIBRATION_PRIOR_WEIGHT if k is None else k
    if not scores:
        return llm_difficulty
    observed = 1 - sum(scores) / len(scores)
    return (k * llm_difficulty + len(scores) * observed) / (k + len(scores))


def recalibrate(db: Session, question: Question) -> float:
    scores = list(db.scalars(select(LearningEvent.llm_score).where(LearningEvent.question_id == question.id)))
    question.calibrated_difficulty = round(shrink(question.llm_difficulty, scores), 4)
    return question.calibrated_difficulty


def report(db: Session) -> dict:
    """Per claimed-difficulty bin: how learners actually scored, plus LLM-vs-baseline disagreement."""
    rows = db.execute(select(Question.llm_difficulty, LearningEvent.llm_score, LearningEvent.baseline_score)
                      .join(LearningEvent, LearningEvent.question_id == Question.id)).all()
    bins: dict[str, list] = {}
    for d, s, b in rows:
        bins.setdefault("easy" if d < 0.4 else "medium" if d < 0.7 else "hard", []).append((s, b))
    out = {k: {"n": len(v), "mean_llm_score": round(sum(s for s, _ in v) / len(v), 3),
               "mean_baseline_score": round(sum(b for _, b in v) / len(v), 3)} for k, v in bins.items()}
    gap = round(sum(abs(s - b) for _, s, b in rows) / len(rows), 3) if rows else None
    changed = db.scalar(select(func.count()).select_from(Question).where(
        func.abs(Question.calibrated_difficulty - Question.llm_difficulty) > 0.05))
    return {"bins": out, "mean_abs_llm_baseline_gap": gap, "questions_recalibrated": changed, "n_events": len(rows)}
