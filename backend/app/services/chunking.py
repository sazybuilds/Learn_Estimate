import re


def learning_objectives(text: str, max_objectives: int = 4) -> list[str]:
    """Split a passage into up to four contiguous, independently assessable sentence groups."""
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text.strip()) if part.strip()]
    if not sentences:
        return []
    count = min(max_objectives, len(sentences))
    groups = []
    for index in range(count):
        start = index * len(sentences) // count
        end = (index + 1) * len(sentences) // count
        groups.append(" ".join(sentences[start:end]))
    return groups


def chunk_text(text: str, max_chars: int = 700) -> list[str]:
    """Greedy paragraph packing. A single paragraph longer than max_chars is kept whole."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        if cur and len(cur) + len(p) + 2 > max_chars:
            chunks.append(cur)
            cur = p
        else:
            cur = f"{cur}\n\n{p}" if cur else p
    if cur:
        chunks.append(cur)
    return chunks
