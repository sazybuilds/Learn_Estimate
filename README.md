# Adaptive Exam

Adaptive Exam turns lecture notes into a short, explainable exam. It tracks concept-level mastery and uncertainty, compares an LLM grader with a deterministic keyword baseline, and reports what to review.

## Run it locally

Follow [SETUP.md](./SETUP.md) for Windows setup, the optional PostgreSQL database, Gemini configuration, and troubleshooting.

The quickest offline path uses SQLite and the deterministic mock scorer:

1. Install the backend requirements and run `python -m pytest -q` from `backend`.
2. Start the API with `uvicorn app.main:app --reload --env-file ..\.env`.
3. Install frontend packages and run `npm run dev` from `frontend`.
4. Open `http://localhost:3000`; the API docs are at `http://localhost:8000/docs`.

The default mock is useful for testing the full app without network access, but it is lexical—not semantic. Do not use mock scores as evidence that the LLM grader is accurate. To run the labelled scorer comparison, configure Gemini and run `python -m scripts.evaluate` from `backend`.

The included six-case set was checked offline with the mock scorer: mock MAE **0.221** / correlation **0.731**, keyword baseline MAE **0.389** / correlation **0.333**. This only describes this tiny illustrative set; because the mock also scores lexical overlap, these numbers are **not** evidence of Gemini quality or a meaningful real-world comparison.

## Project guide

- [SETUP.md](./SETUP.md) — install, configure, run, and troubleshoot the app.
- [MASTER_NOTES.md](./MASTER_NOTES.md) — architecture, algorithms, trade-offs, and limitations.
- [AGENT_HANDOFF.md](./AGENT_HANDOFF.md) — implementation status and next engineering steps.
- `backend/sample_data/` — sample lecture and labelled evaluation answers.
