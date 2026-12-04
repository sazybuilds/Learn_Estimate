"""Offline demo: simulates a student who knows concept 1 well and concept 3 poorly.
Run from backend/:  python -m scripts.demo
"""
import os
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)
text = (Path(__file__).parent.parent / "sample_data" / "sample_lecture.md").read_text()
paras = text.split("\n\n")
src = c.post("/api/sources", json={"title": "Photosynthesis", "text": text}).json()
sid = c.post("/api/sessions", json={"source_id": src["source_id"], "learner_id": "demo"}).json()["session_id"]
by_concept = {x["id"]: p for x, p in zip(src["concepts"], paras)}
while True:
    s = c.get(f"/api/sessions/{sid}/next").json()
    print(f"-> {s['action']:9} {s.get('text', '')[:70]} | {s['reasons'][0]}")
    if s["action"] == "complete":
        break
    if s["action"] == "question":
        knows = s["concept_id"] == src["concepts"][0]["id"]
        ans = by_concept[s["concept_id"]] if knows else "Something about plants and light."
        r = c.post(f"/api/sessions/{sid}/answers", json={"question_id": s["question_id"], "answer": ans}).json()
        print(f"   llm={r['llm_score']:.2f} baseline={r['baseline_score']:.2f} ({r['outcome']})")
print("\nFINAL REPORT")
for k in c.get(f"/api/sessions/{sid}/report").json()["concepts"]:
    print(f"{k['name']:28} {k['label']:12} llm={k['llm_mastery']:.2f}±{k['uncertainty']:.2f} baseline={k['baseline_mastery']:.2f}")
print("\nCALIBRATION", c.get("/api/calibration/report").json())
