"""Offline demo: shows contrasting mastery for two objectives in the same concept.
Run from backend/:  python -m scripts.demo
"""
import os
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)
text = (Path(__file__).parent.parent / "sample_data" / "sample_lecture.md").read_text()
src = c.post("/api/sources", json={"title": "Photosynthesis", "text": text}).json()
sid = c.post("/api/sessions", json={"source_id": src["source_id"], "learner_id": "demo"}).json()["session_id"]
first_step = c.get(f"/api/sessions/{sid}/next").json()
c.post(
    f"/api/sessions/{sid}/answers",
    json={"question_id": first_step["question_id"], "answer": first_step["objective_text"]},
)
second_step = c.get(f"/api/sessions/{sid}/next").json()
c.post(
    f"/api/sessions/{sid}/answers",
    json={"question_id": second_step["question_id"], "answer": "I am not sure how this process works."},
)
print("\nFINAL REPORT")
concept = next(
    item for item in c.get(f"/api/sessions/{sid}/report").json()["concepts"]
    if item["concept_id"] == first_step["concept_id"]
)
print(f"{concept['name']} concept roll-up: AI={concept['llm_mastery']:.2f} ±{concept['uncertainty']:.2f}")
for objective in concept["objectives"][:2]:
    print(
        f"  {objective['name'][:52]:52} {objective['label']:12} "
        f"AI={objective['llm_mastery']:.2f} ±{objective['uncertainty']:.2f} "
        f"baseline={objective['baseline_mastery']:.2f} attempts={objective['attempts']}"
    )
next_step = c.get(f"/api/sessions/{sid}/next").json()
print(f"\nNEXT PATH: {next_step['action']} — {next_step['reasons'][0]}")
print("\nDEMO SUMMARY: two answers on separate objectives in the same concept")
print("\nCALIBRATION", c.get("/api/calibration/report").json())
