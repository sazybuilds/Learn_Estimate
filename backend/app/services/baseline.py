"""Deterministic baseline: TF-IDF keyword coverage. No LLM involved, by design."""
import math
import re
from collections import Counter

STOP = set("""a an the and or but if then else of to in on at by for with from as is are was were be been being it its
this that these those which who whom whose what when where why how not no nor so than too very can could should would
may might must will shall do does did done have has had having into over under between within without about also
such their there they them he she his her we our you your i me my more most other some any each both all one two""".split())


def stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s", "ly"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def content_terms(text: str) -> list[str]:
    return [stem(w) for w in re.findall(r"[a-z][a-z\-']+", text.lower()) if w not in STOP and len(w) > 2]


def top_keywords(chunk: str, all_chunks: list[str], k: int = 6) -> list[str]:
    n = len(all_chunks)
    df = Counter()
    for c in all_chunks:
        df.update(set(content_terms(c)))
    tf = Counter(content_terms(chunk))
    scored = {t: f * (math.log((1 + n) / (1 + df[t])) + 1) for t, f in tf.items()}
    return [t for t, _ in sorted(scored.items(), key=lambda kv: (-kv[1], kv[0]))[:k]]


def keyword_coverage(answer: str, keywords: list[str]) -> float:
    """Fraction of concept keywords present in the answer (stemmed). 0.0 if no keywords."""
    if not keywords:
        return 0.0
    got = set(content_terms(answer))
    return sum(1 for k in keywords if k in got) / len(keywords)
