from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
LECTURE = (Path(__file__).parent.parent / "sample_data" / "sample_lecture.md").read_text()


def _start():
    src = client.post("/api/sources", json={"title": "Photosynthesis", "text": LECTURE}).json()
    sid = client.post("/api/sessions", json={"source_id": src["source_id"], "learner_id": "t"}).json()["session_id"]
    return src, sid


def test_ingest_creates_concepts_with_keywords():
    src, _ = _start()
    assert len(src["concepts"]) == 3 and all(c["keywords"] for c in src["concepts"])


def test_full_flow_good_vs_bad_answers():
    src, sid = _start()
    step = client.get(f"/api/sessions/{sid}/next").json()
    assert step["action"] == "question"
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
    for _ in range(20):
        s = client.get(f"/api/sessions/{sid}/next").json()
        actions.append(s["action"])
        if s["action"] == "complete":
            break
        if s["action"] == "question":
            client.post(f"/api/sessions/{sid}/answers", json={"question_id": s["question_id"], "answer": "I don't know"})
    assert "review" in actions and actions[-1] == "complete"
    rep = client.get(f"/api/sessions/{sid}/report").json()
    labels = {c["label"] for c in rep["concepts"]}
    assert "weakness" in labels
    assert all(len(c["history"]) == c["attempts"] for c in rep["concepts"])


def test_calibration_report_and_question_reuse():
    for _ in range(2):
        _, sid = _start()
        s = client.get(f"/api/sessions/{sid}/next").json()
        client.post(f"/api/sessions/{sid}/answers", json={"question_id": s["question_id"], "answer": "no idea"})
    rep = client.get("/api/calibration/report").json()
    assert rep["n_events"] >= 2 and rep["mean_abs_llm_baseline_gap"] is not None
