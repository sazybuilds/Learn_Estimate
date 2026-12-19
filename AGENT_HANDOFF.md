# AGENT_HANDOFF.md — read this first if you are continuing the build

> Audience: another AI coding agent. Keep this file accurate. Update the **Status**, **Next steps**
> and **Changelog** sections every session. Human-facing explanations go in `MASTER_NOTES.md` (see Rule 1).

## 1. Product in one paragraph
Learn / Estimate is a teacher-led classroom comprehension tool. Teachers create a session and share its join code; students join on their own devices and answer the same timed, open-ended conceptual questions by typing or voice-to-text. Teachers may write questions verbatim with or without lesson notes, or generate questions from notes. Gemini grades against notes when supplied and uses general knowledge otherwise; the LLM score is paired with a deterministic keyword reference. See `PRODUCT_VISION.md` for remaining requirements and limitations.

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
  models.py            Source, Chunk, Concept, LearningObjective, ExamSession, ClassroomSession, ClassroomQuestion, ClassroomParticipant, Question, ObjectiveQuestion, LearningEvent, ObjectiveResult, ConceptState, ObjectiveState, MasterySnapshot
  schemas.py           request bodies (pydantic)
  main.py              app + CORS + create_all (no Alembic yet)
  routers/api.py       HTTP layer, including classroom lifecycle, prefix /api
  services/
    chunking.py        paragraph packing
    baseline.py        stemming, TF-IDF keywords, keyword_coverage()  <- the baseline engine, NO LLM allowed here
    llm.py             MockProvider, GeminiProvider, get_provider()   <- the ONLY place that talks to an LLM
    mastery.py         Beta posterior update/mean/uncertainty, outcome labels
    calibration.py     shrink() / recalibrate() / report()
    path.py            pure rule policy over learning objectives -> {action, reasons}
    exam.py            orchestration: ingest_source, start_session, next_step, submit_answer
    report.py          per-learner concept report (labels, strengths, gaps, history)
    classroom.py       room codes, participants, shared timed questions, class report
backend/tests/         test_units.py (pure logic), test_flow.py (API end-to-end, mock provider)
backend/scripts/demo.py  offline simulated-student demo
backend/sample_data/sample_lecture.md
frontend/app/page.tsx  teacher state machine: prepare -> lobby -> live questions -> class report
frontend/app/join/page.tsx  student join-code and timed response flow
frontend/lib/api.ts    typed API client
backend/app/services/evaluation.py  MAE and correlation comparison against labelled cases
backend/scripts/evaluate.py         runs the labelled comparison with the selected scorer
```

The project is stored directly in the workspace root (no duplicate nested `adaptive-exam` folders).

## 4. API (prefix `/api`)
| Method & path | Purpose |
|---|---|
| `POST /sources` `{title,text}` | chunk, extract concepts, split into up to four sentence-group objectives per concept → `{source_id, concepts[]}` |
| `POST /sessions` `{source_id, learner_id}` | create exam session + ConceptState rows |
| `POST /classrooms` `{source_id, question_limit, time_limit_seconds}` or `{topic, notes?, questions?, time_limit_seconds}` | create a room from an existing source, teacher-written questions, or generated questions |
| `POST /classrooms/join` `{join_code, display_name}` | join a room and create the student's assessment session |
| `GET /classrooms/{id}` | teacher lobby/live state, participants, submissions, and remaining time |
| `POST /classrooms/{id}/questions/next` | start/advance a shared question or end after the configured count |
| `GET /classrooms/{id}/participants/{session_id}` | student polling endpoint for question and remaining time |
| `GET /classrooms/{id}/report` | individual learner reports and recurring missing indicators after completion |
| `GET /sessions/{id}/next` | objective-level policy decision: `question` (with objective id/name/text) / `review` / `complete`; always includes `reasons[]`. Idempotent while a question is pending |
| `POST /sessions/{id}/answers` `{question_id,answer,response_ms}` | scores both engines, logs LearningEvent, updates mastery, snapshot, recalibrates; classroom answers are rejected if the shared question is inactive or its timer expired |
| `GET /sessions/{id}/report` | per-concept roll-up and nested objective mastery (AI ± uncertainty), objective baseline, labels, and per-attempt history |
| `GET /calibration/report` | claimed-difficulty bins vs observed scores; mean |LLM−baseline| gap |

## 5. Core algorithms (exact behaviour — tests depend on these)
- **Mastery**: independent Beta(α,β) prior (1,1) for each learning objective, plus the existing broad concept roll-up. Per answer: `w = 0.5 + calibrated_difficulty`; `α += score·w`, `β += (1−score)·w`. Mastery = α/(α+β); uncertainty = Beta std-dev.
- **Baseline mastery** = mean of per-objective `keyword_coverage` across attempts; each baseline is derived from the objective's own indicator terms. The concept-level baseline remains the mean of its attempts.
- **Calibration**: `calibrated = (K·llm_difficulty + n·(1−mean_score)) / (K+n)`, K=3. Recomputed after every answer on that question. Questions are **banked and reused** across sessions (match: unasked in this session and |calibrated − target| ≤ 0.15) — reuse is what gives calibration data.
- **Objective extraction**: sentence-boundary split each chunk into at most four contiguous groups. These are assessable proxies, not a curriculum skill taxonomy.
- **Path policy** (order matters): (1) any objective with ≥2 consecutive scores <0.4 → `review` (counter resets when review is issued); (2) all objectives mastered (mastery ≥0.75 and uncertainty ≤0.15) or at their per-objective question budget (4) → `complete`; (3) unassessed objective → easy (0.3) question; (4) else the objective with lowest `mastery − 0.5·uncertainty`, target difficulty `mastery + 0.1` clamped to [0.2, 0.9].
- **Report labels**: at concept and objective levels, `strength` ≥0.7; `weakness` <0.4 (promoted to `growth_area` if mastery rose >0.1); otherwise `growth_area`; `not_assessed` if 0 attempts. Gaps come from the latest concept attempt.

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
**Verified:** 31 backend unit/API tests, including shared-room lifecycle, teacher-written questions with and without notes, Gemini prompt mode, and API-enforced timeout cases; frontend TypeScript check and Next.js production build. Testing on a separate physical LAN device and live Gemini scoring remain to be verified in the target environment.
**Not verified here:** Gemini against a real API key; PostgreSQL, because Docker and local PostgreSQL tools are unavailable on this machine.
**Current product framing:** teacher room creation, optional teacher-written questions and lesson notes, student join-by-code, shared question display, server-enforced timers, student response tracking, and per-question learner reports are implemented. Gemini uses general knowledge if lesson notes are omitted, so those results are not independently verified. The browser UI polls for room/question changes. Use `SETUP.md` for same-LAN phone testing.
**Known limitations / bugs to be aware of**
1. `MockProvider.evaluate` is lexical, so it correlates strongly with the baseline. **The baseline-vs-LLM comparison is only meaningful with `LLM_PROVIDER=gemini`.** Do not draw conclusions from mock output.
2. Mock concept names are weak ("Electron / Atp"); mock questions repeat identical text at the same difficulty tier. The mock remains lexical and cannot demonstrate semantic grading.
3. One broad concept per chunk; up to four sentence-group learning objectives are derived within it. These are finer-grained proxies, not validated instructional skills.
4. No auth; `learner_id` is a free-text string. No rate limiting; LLM calls are synchronous inside request handlers.
5. Tables created with `create_all`; no Alembic migrations.
6. Calibration is confounded by learner ability (a hard question tried only by weak students looks harder than it is).
7. Prompt-injection: student answers are fenced in `<answer>` tags in the Gemini prompt but not otherwise defended.
8. Learning objectives are sentence-group proxies (maximum four per concept); sentence segmentation does not guarantee pedagogically correct skills.
9. Older sessions keep their concept-level history; pre-upgrade events are not retroactively assigned to learning objectives.

## 8. Next steps (suggested priority)
1. Add authentication/authorization, room ownership, privacy controls, retention policy, and rate limits before any public deployment.
2. Add teacher-authored rubrics and clearer evidence/source attribution in reports; do not present keyword gaps as definitive misconceptions.
3. Add explicit pause/resume and consider WebSockets if polling is not sufficient for classroom scale.
4. Configure a Gemini key and run the live provider and labelled evaluation as described in `SETUP.md`; review the scores before making quality claims.
5. Run the Docker-backed PostgreSQL path and add a PostgreSQL CI job once Docker/CI is available.
6. Add Alembic migrations before evolving deployed schemas; add explicit LLM request timeouts and background work if latency/concurrency becomes a concern.
7. Improve concept extraction to support multiple concepts per chunk and prerequisite relationships; record a short demo once the live environment is configured.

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
- Session 3: introduced per-learning-objective mastery, objective-specific questions and baseline scores, objective-level report/history, and targeted review policy while retaining concept roll-ups; updated dashboard, tests, demo and decision/limitations docs; verified 24 tests, demo, frontend build/type check, clean dependency audit, and full browser report flow.
- Session 4: reframed the app for teacher-led lesson check-ins, added voice dictation in supported browsers, and recorded the distinction between the current one-learner preview and the target live classroom product.
- Session 5: implemented the shared classroom lifecycle, join-code student flow, synchronized question progression with server-side deadlines, class reporting, and LAN testing instructions.
- Session 6: added teacher-written questions with optional reference notes, question-level learner strengths/gaps, and Gemini general-knowledge grading when notes are omitted; live Gemini behavior still requires a local API key and manual verification.
