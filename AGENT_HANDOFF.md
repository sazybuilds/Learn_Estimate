# AGENT_HANDOFF.md — read this first if you are continuing the build

> Audience: another AI coding agent. Keep this file accurate. Update the **Status**, **Next steps**
> and **Changelog** sections every session. Human-facing explanations go in `MASTER_NOTES.md` (see Rule 1).

## 1. Product in one paragraph
A Knowledge-Tracing & Adaptive Examination platform. A student pastes lecture notes; the system chunks them
into concepts, asks questions, scores each answer with **two engines** (LLM semantic score vs deterministic
TF-IDF keyword baseline), maintains per-concept mastery with uncertainty, calibrates question difficulty from
observed results, and picks the next step (new question / re-read passage / finish). A report gives strengths,
weaknesses, growth areas. Origin: a hackathon-style brief — *learning event model, mastery estimation,
calibration, learner-path analysis; main challenge = compare with simple baselines and document limits;
showcase = working prototype + sample data + tested core flows + short demo + README on decisions.*
Chosen option: **API-integrated knowledge tracing** (LLM estimates mastery), with rule-based path policy.

## 2. Stack
| Layer | Choice | Notes |
|---|---|---|
| API | FastAPI, **sync** SQLAlchemy 2.0 | async deferred (see §8) |
| DB | SQLite default (tests/dev), **PostgreSQL** via `DATABASE_URL` | `docker-compose.yml` provides Postgres |
| LLM | `MockProvider` (default) / `GeminiProvider` | selected by `LLM_PROVIDER` |
| Frontend | Next.js 16 (App Router) + React 19 + TypeScript + Recharts 3 | Use Node 20.9+ |

## 3. Repo map
```
backend/app/
  config.py            env-driven settings
  db.py                engine/session/Base (StaticPool for in-memory sqlite)
  models.py            Source, Chunk, Concept, ExamSession, Question, LearningEvent, ConceptState, MasterySnapshot
  schemas.py           request bodies (pydantic)
  main.py              app + CORS + create_all (no Alembic yet)
  routers/api.py       thin HTTP layer, prefix /api
  services/
    chunking.py        paragraph packing
    baseline.py        stemming, TF-IDF keywords, keyword_coverage()  <- the baseline engine, NO LLM allowed here
    llm.py             MockProvider, GeminiProvider, get_provider()   <- the ONLY place that talks to an LLM
    mastery.py         Beta posterior update/mean/uncertainty, outcome labels
    calibration.py     shrink() / recalibrate() / report()
    path.py            pure rule policy decide_next() -> {action, reasons}
    exam.py            orchestration: ingest_source, start_session, next_step, submit_answer
    report.py          per-concept report (labels, strengths, gaps, history)
backend/tests/         test_units.py (pure logic), test_flow.py (API end-to-end, mock provider)
backend/scripts/demo.py  offline simulated-student demo
backend/sample_data/sample_lecture.md
frontend/app/page.tsx  single-page state machine: setup -> exam -> report
frontend/lib/api.ts    typed API client
backend/app/services/evaluation.py  MAE and correlation comparison against labelled cases
backend/scripts/evaluate.py         runs the labelled comparison with the selected scorer
```

The project is stored directly in the workspace root (no duplicate nested `adaptive-exam` folders).

## 4. API (prefix `/api`)
| Method & path | Purpose |
|---|---|
| `POST /sources` `{title,text}` | chunk + extract concepts + baseline keywords → `{source_id, concepts[]}` |
| `POST /sessions` `{source_id, learner_id}` | create exam session + ConceptState rows |
| `GET /sessions/{id}/next` | policy decision: `question` (with `question_id`,`text`) / `review` (with `passage`) / `complete`; always includes `reasons[]`. Idempotent while a question is pending |
| `POST /sessions/{id}/answers` `{question_id,answer,response_ms}` | scores both engines, logs LearningEvent, updates mastery, snapshot, recalibrates. 409 if not the pending question |
| `GET /sessions/{id}/report` | per-concept mastery (AI ± uncertainty), baseline, label, strengths, gaps, history |
| `GET /calibration/report` | claimed-difficulty bins vs observed scores; mean |LLM−baseline| gap |

## 5. Core algorithms (exact behaviour — tests depend on these)
- **Mastery**: Beta(α,β) prior (1,1). Per answer: `w = 0.5 + calibrated_difficulty`; `α += score·w`, `β += (1−score)·w`. Mastery = α/(α+β); uncertainty = Beta std-dev.
- **Baseline mastery** = mean of `keyword_coverage` across attempts on that concept (simple cumulative average).
- **Calibration**: `calibrated = (K·llm_difficulty + n·(1−mean_score)) / (K+n)`, K=3. Recomputed after every answer on that question. Questions are **banked and reused** across sessions (match: unasked in this session and |calibrated − target| ≤ 0.15) — reuse is what gives calibration data.
- **Path policy** (order matters): (1) any concept with ≥2 consecutive scores <0.4 → `review` (counter resets when review is issued); (2) all concepts mastered (mastery ≥0.75 and uncertainty ≤0.15) or at the per-concept question budget (4) → `complete`; (3) unassessed concept → easy (0.3) question; (4) else the concept with lowest `mastery − 0.5·uncertainty`, target difficulty `mastery + 0.1` clamped to [0.2, 0.9].
- **Report labels**: `strength` ≥0.7; `weakness` <0.4 (promoted to `growth_area` if mastery rose >0.1); otherwise `growth_area`; `not_assessed` if 0 attempts. Gaps come from the *latest* attempt only.

## 6. How to run
```bash
cd backend
python -m pip install -r requirements.txt
python -m pytest -q
python -m scripts.demo
uvicorn app.main:app --reload --env-file ..\.env
# Frontend in another terminal: cd frontend; npm install; npm run dev
# PostgreSQL and full Windows setup: see SETUP.md
```

## 7. Status at handoff
**Verified:** 20 backend unit/API tests; mock demo; frontend strict TypeScript check; Next.js production build; `npm audit` (zero advisories); live production UI smoke test through source creation, first answer, and next-question rendering. Frontend dependencies are installed and locked.
**Not verified here:** Gemini against a real API key; PostgreSQL, because Docker and local PostgreSQL tools are unavailable on this machine; complete browser-driven report/review flow (the API's full exam/report flow is covered by integration tests).
**Known limitations / bugs to be aware of**
1. `MockProvider.evaluate` is lexical, so it correlates strongly with the baseline. **The baseline-vs-LLM comparison is only meaningful with `LLM_PROVIDER=gemini`.** Do not draw conclusions from mock output.
2. Mock concept names are weak ("Electron / Atp"); mock questions repeat identical text at the same difficulty tier.
3. One concept per chunk; a chunk with several ideas is graded as one concept.
4. No auth; `learner_id` is a free-text string. No rate limiting; LLM calls are synchronous inside request handlers.
5. Tables created with `create_all`; no Alembic migrations.
6. Calibration is confounded by learner ability (a hard question tried only by weak students looks harder than it is).
7. Prompt-injection: student answers are fenced in `<answer>` tags in the Gemini prompt but not otherwise defended.

## 8. Next steps (suggested priority)
1. Configure a Gemini key and run the live provider and labelled evaluation as described in `SETUP.md`; review the scores before making quality claims.
2. Run the Docker-backed PostgreSQL path and add a PostgreSQL CI job once Docker/CI is available.
3. Add Alembic migrations before evolving deployed schemas.
4. Add authentication, authorization, privacy controls, and rate limits before any public deployment.
5. Add explicit LLM request timeouts and background work if latency/concurrency becomes a concern.
6. Improve concept extraction to support multiple concepts per chunk and prerequisite relationships.
7. Record a short demo once the live environment is configured.

## 9. Rules for agents working here
1. **MASTER_NOTES.md is mandatory maintenance.** Every change to design, algorithm, schema or API must add/adjust the matching section there (decision, rationale, trade-off, code explanation) in plain language for a human reader, and add a line to its Change Log. Do this in the same session as the code change.
2. Only `services/llm.py` may call an LLM. `services/baseline.py` must stay LLM-free (it is the control in the experiment).
3. Keep `path.py` and `mastery.py` pure (no DB/IO) so they stay unit-testable.
4. Every new behaviour gets a test; run `python -m pytest -q` before finishing.
5. Don't silently change the algorithm constants in §5; if you do, update this file, tests and MASTER_NOTES.
6. Report uncertainty honestly — never present the LLM score as ground truth.

## 10. Changelog
- Session 1: initial scaffold, backend core complete with mock LLM, 10 passing tests, frontend scaffold, docs.
- Session 2: flattened duplicate project nesting; validated Gemini JSON contracts with explicit provider errors; completed typed frontend states; added a labelled scorer-evaluation harness and Windows/PostgreSQL setup guide; upgraded vulnerable frontend dependencies and documented offline evaluation results.
