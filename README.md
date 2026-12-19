# Learn / Estimate

Learn / Estimate helps teachers assess conceptual understanding after a lesson. A teacher enters a topic, writes up to five questions or asks AI to generate them from lesson notes, then shares a classroom join code. Students join from their own devices, answer the same timed open-ended questions by typing or voice dictation, and the teacher reviews question-level strengths and gaps for each learner plus recurring class gaps.

Lesson notes are optional when teachers write the questions. With Gemini enabled, answers are graded against supplied notes when present; without notes, Gemini uses the topic, teacher-written question, and general knowledge, which may be wrong. The configured LLM is paired with a deterministic keyword reference. The offline mock is lexical, not semantic. Rubrics, independent fact verification, authentication, and production privacy controls are not implemented. See [PRODUCT_VISION.md](./PRODUCT_VISION.md) for requirements and status.

## What makes the mastery estimates finer-grained

When AI generates questions, each passage is split into up to four contiguous sentence-group learning objectives. Teacher-written questions are used verbatim and each is tracked as its own objective. Every learner's response updates mastery, uncertainty, strengths, and gaps; the teacher report shows this evidence per question and across the class. Automatically derived objectives are proxies, not a validated curriculum taxonomy. The original adaptive single-learner API flow remains available for development and tests.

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
