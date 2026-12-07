from pathlib import Path

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Chunk, Concept, ConceptState, ExamSession, Source

client = TestClient(app)
LECTURE = (Path(__file__).parent.parent / "sample_data" / "sample_lecture.md").read_text()


def _start():
    src = client.post("/api/sources", json={"title": "Photosynthesis", "text": LECTURE}).json()
    sid = client.post("/api/sessions", json={"source_id": src["source_id"], "learner_id": "t"}).json()["session_id"]
    return src, sid


def test_ingest_creates_concepts_with_keywords():
    src, _ = _start()
    assert len(src["concepts"]) == 3 and all(c["keywords"] for c in src["concepts"])
    assert all(c["objective_count"] > 1 for c in src["concepts"])


def test_report_distinguishes_mastery_within_a_single_concept():
    source, sid = _start()

    step = client.get(f"/api/sessions/{sid}/next").json()
    assert step["objective_id"] and step["objective_text"]
    client.post(
        f"/api/sessions/{sid}/answers",
        json={"question_id": step["question_id"], "answer": step["objective_text"]},
    )

    second_step = client.get(f"/api/sessions/{sid}/next").json()
    assert second_step["concept_id"] == step["concept_id"]
    assert second_step["objective_id"] != step["objective_id"]
    client.post(
        f"/api/sessions/{sid}/answers",
        json={"question_id": second_step["question_id"], "answer": "I don't know"},
    )

    concept = next(
        item for item in client.get(f"/api/sessions/{sid}/report").json()["concepts"]
        if item["concept_id"] == step["concept_id"]
    )
    strong, weak = concept["objectives"][:2]
    assert strong["attempts"] == weak["attempts"] == 1
    assert strong["baseline_mastery"] > weak["baseline_mastery"]
    assert strong["llm_mastery"] > weak["llm_mastery"]


def test_existing_session_gets_objectives_without_changing_existing_tables():
    db = SessionLocal()
    try:
        source = Source(title="Legacy", text="Chlorophyll absorbs sunlight. Light reactions create ATP and NADPH.")
        db.add(source)
        db.flush()
        chunk = Chunk(source_id=source.id, idx=0, text=source.text)
        db.add(chunk)
        db.flush()
        concept = Concept(
            source_id=source.id,
            chunk_id=chunk.id,
            name="Legacy concept",
            keywords=["chlorophyll"],
        )
        db.add(concept)
        db.flush()
        session = ExamSession(source_id=source.id, learner_id="legacy")
        db.add(session)
        db.flush()
        db.add(ConceptState(session_id=session.id, concept_id=concept.id))
        db.commit()
        sid = session.id
    finally:
        db.close()

    step = client.get(f"/api/sessions/{sid}/next").json()

    assert step["action"] == "question"
    assert step["objective_id"]
    assert step["objective_text"]


def test_full_flow_good_vs_bad_answers():
    src, sid = _start()
    step = client.get(f"/api/sessions/{sid}/next").json()
    assert step["action"] == "question"
    assert step["objective_id"] and step["objective_name"] and step["objective_text"]
    # idempotent while pending
    assert client.get(f"/api/sessions/{sid}/next").json()["question_id"] == step["question_id"]
    # wrong question id rejected
    assert client.post(f"/api/sessions/{sid}/answers",
                       json={"question_id": 9999, "answer": "x"}).status_code == 409
    good = LECTURE.split("\n\n")[0]
    r = client.post(f"/api/sessions/{sid}/answers", json={"question_id": step["question_id"], "answer": good}).json()
    assert r["outcome"] == "correct" and r["baseline_score"] > 0.8
    # now answer badly until the policy reacts (review or complete), never loops forever
    actions = []
    for _ in range(100):
        s = client.get(f"/api/sessions/{sid}/next").json()
        actions.append(s["action"])
        if s["action"] == "complete":
            break
        if s["action"] == "review":
            assert s["objective_id"] and s["objective_name"] and s["objective_text"]
        if s["action"] == "question":
            client.post(f"/api/sessions/{sid}/answers", json={"question_id": s["question_id"], "answer": "I don't know"})
    assert "review" in actions and actions[-1] == "complete"
    rep = client.get(f"/api/sessions/{sid}/report").json()
    labels = {c["label"] for c in rep["concepts"]}
    assert "weakness" in labels
    assert all(len(c["history"]) == c["attempts"] for c in rep["concepts"])
    assert all(c["objectives"] for c in rep["concepts"])
    assert all(
        len(objective["history"]) == objective["attempts"]
        for c in rep["concepts"]
        for objective in c["objectives"]
    )


def test_calibration_report_and_question_reuse():
    for _ in range(2):
        _, sid = _start()
        s = client.get(f"/api/sessions/{sid}/next").json()
        client.post(f"/api/sessions/{sid}/answers", json={"question_id": s["question_id"], "answer": "no idea"})
    rep = client.get("/api/calibration/report").json()
    assert rep["n_events"] >= 2 and rep["mean_abs_llm_baseline_gap"] is not None
