# Learn / Estimate

Learn / Estimate is a classroom-comprehension prototype for teachers. It turns lesson notes into open-ended conceptual questions, accepts typed or browser-dictated responses, and produces an explainable report of strengths, gaps, and mastery estimates. AI estimates are compared with a deterministic keyword reference.

The current app runs one learner assessment at a time. Shared live classrooms, join codes, teacher-authored rubrics, strict timers, multi-student reports, and cross-source grading are part of the product vision but are not implemented in the prototype. See [PRODUCT_VISION.md](./PRODUCT_VISION.md) for requirements and status.

## What makes the mastery estimates finer-grained

Each passage is split into up to four contiguous sentence-group learning objectives. The adaptive exam targets one objective at a time, scores the response against that objective's passage, and updates its own Beta mastery estimate, uncertainty, and keyword-baseline average. Teachers can expand each concept in the report to inspect objective-level evidence, answer indicators, and AI-versus-baseline history. The original per-concept estimate remains as a broader roll-up. These objective groups are automatically derived proxies, not a teacher-authored or validated curriculum taxonomy.

The path policy visits unassessed objectives first, then prioritizes the lowest mastery-minus-half-uncertainty objective, schedules review after two consecutive low objective scores, and stops when objectives are mastered or reach their question budget. Each learning event remains linked to its question, concept, answer and paired scores; a separate objective association preserves which fine-grained objective the question assessed. New objective tables are added by SQLAlchemy `create_all`; existing concepts and sessions receive objective rows when used, so this change does not add columns to existing tables.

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

- [PRODUCT_VISION.md](./PRODUCT_VISION.md) — product goals, teacher/student workflows, requirements, and implementation status.
- [SETUP.md](./SETUP.md) — install, configure, run, and troubleshoot the app.
- [MASTER_NOTES.md](./MASTER_NOTES.md) — architecture, algorithms, trade-offs, and limitations.
- [AGENT_HANDOFF.md](./AGENT_HANDOFF.md) — implementation status and next engineering steps.
- `backend/sample_data/` — sample lecture and labelled evaluation answers.
- `python -m scripts.demo` — short offline walkthrough showing strong and weak objectives within the same lecture.
