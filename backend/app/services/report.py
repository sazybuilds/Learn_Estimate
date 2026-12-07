from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Concept,
    ConceptState,
    ExamSession,
    LearningEvent,
    LearningObjective,
    MasterySnapshot,
    ObjectiveResult,
    ObjectiveState,
)
from . import mastery


def _objective_report(
    objective: LearningObjective,
    state: ObjectiveState,
    events: list[LearningEvent],
) -> dict:
    alpha, beta, baseline_sum = 1.0, 1.0, 0.0
    history = []
    for index, event in enumerate(events, start=1):
        alpha, beta = mastery.update(alpha, beta, event.llm_score, event.expected_difficulty)
        baseline_sum += event.baseline_score
        history.append({
            "event_id": event.id,
            "llm": round(mastery.mean(alpha, beta), 3),
            "baseline": round(baseline_sum / index, 3),
            "uncertainty": round(mastery.uncertainty(alpha, beta), 3),
        })

    estimate = mastery.mean(state.alpha, state.beta)
    label = (
        "not_assessed" if state.n_attempts == 0 else
        "strength" if estimate >= 0.7 else
        "weakness" if estimate < 0.4 else
        "growth_area"
    )
    if label == "weakness" and len(history) > 1 and history[-1]["llm"] - history[0]["llm"] > 0.1:
        label = "growth_area"
    latest = events[-1] if events else None
    return {
        "objective_id": objective.id,
        "name": objective.name,
        "description": objective.text,
        "keywords": objective.keywords,
        "label": label,
        "attempts": state.n_attempts,
        "llm_mastery": round(estimate, 3),
        "uncertainty": round(mastery.uncertainty(state.alpha, state.beta), 3),
        "baseline_mastery": round(state.baseline_sum / state.n_attempts, 3) if state.n_attempts else None,
        "strengths": sorted({term for event in events for term in event.strengths}),
        "gaps": latest.gaps if latest else [],
        "history": history,
    }


def build(db: Session, session: ExamSession) -> dict:
    concept_rows = db.execute(
        select(Concept, ConceptState)
        .join(ConceptState, ConceptState.concept_id == Concept.id)
        .where(ConceptState.session_id == session.id)
        .order_by(Concept.id)
    ).all()
    snapshots_by_concept = defaultdict(list)
    for snapshot in db.scalars(
        select(MasterySnapshot)
        .where(MasterySnapshot.session_id == session.id)
        .order_by(MasterySnapshot.id)
    ):
        snapshots_by_concept[snapshot.concept_id].append(snapshot)
    events_by_concept = defaultdict(list)
    for event in db.scalars(
        select(LearningEvent)
        .where(LearningEvent.session_id == session.id)
        .order_by(LearningEvent.id)
    ):
        events_by_concept[event.concept_id].append(event)
    objective_events = db.execute(
        select(LearningEvent, ObjectiveResult)
        .join(ObjectiveResult, ObjectiveResult.event_id == LearningEvent.id)
        .where(LearningEvent.session_id == session.id)
        .order_by(LearningEvent.id)
    ).all()
    events_by_objective = defaultdict(list)
    for event, result in objective_events:
        events_by_objective[result.objective_id].append(event)
    objective_rows = db.execute(
        select(LearningObjective, ObjectiveState)
        .join(ObjectiveState, ObjectiveState.objective_id == LearningObjective.id)
        .where(ObjectiveState.session_id == session.id)
        .order_by(LearningObjective.concept_id, LearningObjective.idx)
    ).all()
    objectives_by_concept = defaultdict(list)
    for objective, state in objective_rows:
        objectives_by_concept[objective.concept_id].append((objective, state))

    concepts = []
    for c, s in concept_rows:
        snaps = snapshots_by_concept[c.id]
        evs = events_by_concept[c.id]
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
            "objectives": [
                _objective_report(
                    objective,
                    objective_state,
                    events_by_objective[objective.id],
                )
                for objective, objective_state in objectives_by_concept[c.id]
            ],
            "strengths": sorted({x for e in evs for x in e.strengths}),
            "gaps": sorted({x for e in evs[-1:] for x in e.gaps}),  # gaps from the latest attempt only
            "history": [{"event_id": x.event_id, "llm": round(x.llm_mastery, 3),
                         "baseline": round(x.baseline_mastery, 3)} for x in snaps],
        })
    return {"session_id": session.id, "status": session.status, "concepts": concepts}
