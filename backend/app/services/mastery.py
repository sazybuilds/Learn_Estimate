"""Mastery estimation: Beta-Bernoulli-style posterior per (session, concept).

Each answer adds soft evidence: alpha += score*w, beta += (1-score)*w, with w = 0.5 + difficulty,
so evidence from harder (calibrated) questions counts more. Mean = alpha/(alpha+beta); the Beta
standard deviation is the reported uncertainty.
"""
import math


def evidence_weight(difficulty: float) -> float:
    return 0.5 + difficulty


def update(alpha: float, beta: float, score: float, difficulty: float) -> tuple[float, float]:
    w = evidence_weight(difficulty)
    return alpha + score * w, beta + (1 - score) * w


def mean(alpha: float, beta: float) -> float:
    return alpha / (alpha + beta)


def uncertainty(alpha: float, beta: float) -> float:
    s = alpha + beta
    return math.sqrt(alpha * beta / (s * s * (s + 1)))


def outcome(score: float) -> str:
    return "correct" if score >= 0.7 else "partial" if score >= 0.4 else "incorrect"
