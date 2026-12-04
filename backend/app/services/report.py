from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Concept, ConceptState, ExamSession, LearningEvent, MasterySnapshot
from . import mastery


def build(db: Session, session: ExamSession) -> dict:
    concepts = []
    for c, s in db.execute(select(Concept, ConceptState).join(ConceptState, ConceptState.concept_id == Concept.id)
                           .where(ConceptState.session_id == session.id).order_by(Concept.id)).all():
        snaps = list(db.scalars(select(MasterySnapshot).where(MasterySnapshot.session_id == session.id,
                                MasterySnapshot.concept_id == c.id).order_by(MasterySnapshot.id)))
        evs = list(db.scalars(select(LearningEvent).where(LearningEvent.session_id == session.id,
                              LearningEvent.concept_id == c.id).order_by(LearningEvent.id)))
        m = mastery.mean(s.alpha, s.beta)
        delta = (snaps[-1].llm_mastery - snaps[0].llm_mastery) if len(snaps) > 1 else 0.0
        label = ("not_assessed" if s.n_attempts == 0 else "strength" if m >= 0.7
                 else "weakness" if m < 0.4 else "growth_area")
        if label == "weakness" and delta > 0.1:
            label = "growth_area"  # low but improving
        concepts.append({
            "concept_id": c.id, "name": c.name, "label": label, "attempts": s.n_attempts,
            "llm_mastery": round(m, 3), "uncertainty": round(mastery.uncertainty(s.alpha, s.beta), 3),
            "baseline_mastery": round(s.baseline_sum / s.n_attempts, 3) if s.n_attempts else None,
            "delta": round(delta, 3),
            "strengths": sorted({x for e in evs for x in e.strengths}),
            "gaps": sorted({x for e in evs[-1:] for x in e.gaps}),  # gaps from the latest attempt only
            "history": [{"event_id": x.event_id, "llm": round(x.llm_mastery, 3),
                         "baseline": round(x.baseline_mastery, 3)} for x in snaps],
        })
    return {"session_id": session.id, "status": session.status, "concepts": concepts}
