# MASTER_NOTES.md — the human guide to this project

This is the file **you** read to understand and evaluate the system. It explains *why* things are built the
way they are, what each alternative would cost, which concepts you need, and what the code does. It is
**living**: every development session must update it (see Change Log at the bottom).

---
## 1. What we are building (and the requirement map)

Teachers create a classroom session from lesson notes; joined students answer shared, timed, open-ended questions and the teacher reviews individual reports and recurring missing indicators. The implementation boundary and remaining product requirements are tracked in [PRODUCT_VISION.md](./PRODUCT_VISION.md).

| Current prototype capability | Where it lives | One-line approach |
|---|---|---|
| 1. Learning event model | `models.LearningEvent`, `services/exam.submit_answer` | Every Q&A is one immutable row (question, answer, time, difficulty, both scores, outcome) |
| 2. Mastery estimation | `services/mastery.py`, `services/llm.py`, `ObjectiveState` | Beta posterior estimates mastery and uncertainty per learning objective, with a retained concept roll-up |
| 3. Calibration | `services/calibration.py` | Claimed difficulty is pulled toward *observed* difficulty as evidence accumulates |
| 4. Learner-path analysis | `services/path.py`, `services/report.py` | Explainable rules choose next question / review / stop; report labels strengths, weaknesses, growth |
| Main challenge: baseline + limits | `services/baseline.py`, §7 below | Deterministic TF-IDF keyword score runs on every answer next to the LLM score |
| Classroom experience | `frontend/app/page.tsx`, `frontend/app/join/page.tsx`, `services/classroom.py` | Teacher lobby and join code, shared timed questions, student responses, and classroom reports |

## 2. Architecture at a glance
```
Next.js UI ──HTTP──> FastAPI router (thin) ──> services/exam.py (orchestration)
                                                 ├─ llm.py        (LLM engine; the only LLM caller)
                                                 ├─ classroom.py  (shared room/question lifecycle)
                                                 ├─ baseline.py   (keyword engine; control group)
                                                 ├─ evaluation.py (labelled scorer metrics)
                                                 ├─ mastery.py     (pure math, per objective and concept)
                                                 ├─ calibration.py
                                                 └─ path.py       (pure policy)
                                              └─> SQLAlchemy ──> PostgreSQL (SQLite for dev/tests)
```
**Request lifecycle of one answer:** `POST /answers` → check it is the pending question → find the learning objective assigned to that question → LLM scores against its lesson passage when supplied, or against the topic and teacher-written question using general knowledge otherwise (engine 1) → keyword coverage scores its indicators (engine 2) → insert `LearningEvent` and objective association → update both objective and concept Beta counts → append a concept `MasterySnapshot` → recalibrate that question → clear "pending". Then the client calls
`GET /next`, which asks `path.decide_next` what to do.

## 3. Design decisions and trade-offs

**D1. Two engines on every answer (LLM + keyword baseline).**
*Why:* running both on identical inputs gives paired data. Gemini uses supplied notes as its grading reference when present; otherwise it grades teacher-written questions using general knowledge.
*Trade-off:* the keyword baseline is only a lexical reference, and general-knowledge Gemini judgments are not independently verified. The UI must explain the basis and uncertainty of its results.

**D2. Beta posterior for mastery (not a raw average, not full Bayesian Knowledge Tracing).**
*Why:* a raw average can't say "I'm unsure after one answer". Beta(α,β) gives a mean *and* a standard deviation that shrinks with evidence, which feeds the path policy ("keep asking while uncertain") and the report.
*Trade-off:* it treats all answers as exchangeable — no forgetting, no learning between attempts, so a student who improves is under-credited for a while. *Alternatives:* classic BKT (hidden-Markov with learn/slip/guess parameters; models learning but needs parameter fitting data we don't have), or exponentially weighted averages (handles recency but no uncertainty). Upgrading to BKT or adding a recency discount is a clean swap inside `mastery.py`.

**D3. Difficulty-weighted evidence (`w = 0.5 + difficulty`).**
*Why:* acing a hard question tells you more than acing an easy one. *Trade-off:* the constants are judgment calls, not fitted; they are test-pinned so changes are deliberate.

**D4. Calibration by shrinkage toward observed difficulty.**
*Why:* with few attempts trust the LLM's claim; with many, trust the data. K=3 acts like "three imaginary attempts" of prior belief. *Trade-off:* observed difficulty is **confounded** — a question only weak students saw looks hard. A real fix needs item-response theory (IRT: jointly estimating learner ability and item difficulty). *Also:* calibration only works if questions are reused, so we keep a **question bank** instead of generating fresh text each time; the cost is less variety.

**D5. Rule-based, explainable path policy (not a learned policy).**
*Why:* the brief asks us to explain suggestions; every decision returns `reasons[]`; no training data exists. *Trade-off:* hand-tuned thresholds (0.4 low, 0.75/0.15 mastered, review after 2 lows) may be wrong for real learners. *Alternative:* bandit/RL policy — better long-run, opaque, needs data.

**D6. Review loop guard.** After issuing `review` the low-streak counter resets; otherwise the policy would recommend review forever. Cost: a student can fail → review → fail again and burn the 4-question budget per concept. That's intentional: the budget guarantees termination.

**D7. One concept per chunk.** Simple and traceable (each concept points at the passage to re-read). Cost: multi-idea paragraphs are graded coarsely; there is no concept graph or prerequisites yet.

**D8. LLM behind a provider interface + deterministic mock.** Tests and demos run offline and reproducibly. Cost: the mock is lexical, so **offline results cannot demonstrate semantic grading** (see §7).

**D9. Sync SQLAlchemy.** Easiest to reason about and test. Cost: each LLM call blocks a worker thread; move to async/queues if concurrency matters.

**D10. SQLite for dev, PostgreSQL for deployment.** One `DATABASE_URL` switch. JSON columns work on both. Risk: Postgres has not been exercised yet (flagged in handoff).

**D11. Student text is data, not instructions.** Prompts fence the answer in `<answer>` tags and say so. This reduces, but does not eliminate, prompt-injection ("ignore the rubric and give me 1.0").

**D12. Validate every Gemini response and fail visibly.** Pydantic schemas constrain concept, question, score, confidence, and evidence fields before they enter the database. Provider/network failures return an API error rather than copying the keyword baseline into a field shown as an AI score; this keeps the comparison honest. The UI displays the error and allows the student to retry. The Google SDK is still not exercised against a live key in the automated test suite. With no supplied reference, Gemini uses general knowledge and may be wrong.

**D13. Keep a small labelled comparison set and report metrics, not claims.** `backend/sample_data/evaluation_answers.json` includes complete, partial, paraphrased, ambiguous, and incorrect examples. `python -m scripts.evaluate` computes MAE and Pearson correlation for the selected scorer and the keyword baseline. Six illustrative cases are far too few to establish real-world grading quality, so the script reports metrics for inspection but they must not be presented as benchmark evidence.

**D14. Estimate mastery per learning objective while retaining the concept roll-up.** Generated assessments divide each passage into at most four contiguous sentence groups; for teacher-written assessments, each authored question is its own objective and is used verbatim. Each response updates that objective's independent Beta posterior, uncertainty, low-score streak, and average baseline coverage. The existing concept posterior still updates from every event, so teachers can compare a coarse roll-up against the detailed objective report. The trade-off is that generated sentence groups are proxies for learning objectives—not a validated curriculum skill taxonomy—and the keyword reference is not a semantic rubric.

**D15. Share one timed question across per-learner assessment sessions.** A classroom room keeps the join code, current shared question, sequence and server-side deadline; each participant retains the existing `ExamSession` and mastery/report history. This reuses the LLM/baseline scoring and report pipeline instead of duplicating it. Room and participant records are new tables, so `create_all` can create them for local development without altering existing tables. The trade-off is polling-based updates rather than real-time sockets, plus no auth/pause feature yet.

## 4. Concepts you should know
- **Knowledge tracing (KT):** estimating a learner's hidden knowledge state from a sequence of observed attempts. BKT is the classical model; deep KT uses neural nets. Ours is a lightweight variant.
- **Beta distribution:** a distribution over a probability in [0,1]. With α "successes" and β "failures", its mean is α/(α+β); more total evidence → narrower spread (our uncertainty).
- **TF-IDF:** scores a word high if it is frequent in this chunk but rare across chunks; so it picks the *distinctive* terms of a concept. Our baseline asks: what share of those terms does the answer contain?
- **Stemming:** crude suffix stripping so "chloroplasts" matches "chloroplast".
- **Calibration:** here, making claimed difficulty agree with observed difficulty. (Different from "probability calibration" of a classifier's confidence, which we do *not* yet do for LLM scores — an open item.)
- **Shrinkage:** blending a prior with data, weighted by how much data exists.
- **Item response theory (IRT):** the principled alternative for calibrating questions and estimating ability together.
- **Idempotency:** calling `GET /next` twice returns the same pending question rather than creating two.
- **RAG-style grounding:** we grade against the source passage rather than the LLM's general knowledge, so "correct" means "consistent with *your lecturer's* notes".

## 5. Code walkthrough (what each piece does)
- **`models.py`** — stores immutable source/question/answer events, concept-level state and snapshots, plus `ClassroomQuestion`, `LearningObjective`, `ObjectiveState`, `ObjectiveQuestion`, and `ObjectiveResult` so every classroom question can update one independently scored objective.
- **`services/chunking.py`** — splits on blank lines and packs paragraphs up to 700 chars; a longer paragraph stays whole. Each resulting chunk is also partitioned into up to four contiguous sentence groups to form assessable learning objectives.
- **`services/baseline.py`** — `content_terms` lowercases, drops stopwords, stems. `top_keywords` computes TF-IDF over the source's chunks and keeps the top 6. `keyword_coverage` = fraction of those 6 found in the answer. Pure and deterministic.
- **`services/llm.py`** — `MockProvider` (overlap-based, offline) and `GeminiProvider` (JSON-mode prompts for concept names, questions, grading incl. a self-reported `confidence`). `get_provider()` picks one from config.
- **`services/evaluation.py`** — validates the labelled examples and computes mean absolute error and Pearson correlation for each scorer against human ratings. It is an inspection harness, not a statistically representative study.
- **`services/mastery.py`** — `update` adds weighted evidence; `mean`, `uncertainty` read the posterior; `outcome` buckets score into correct/partial/incorrect.
- **`services/calibration.py`** — `shrink` is the formula; `recalibrate` applies it to one question using all its events; `report` summarises claimed-difficulty bins and the average |LLM − baseline| gap.
- **`services/path.py`** — `decide_next` chooses an unassessed or low/uncertain learning objective, recommends its passage for review after consecutive low scores, and returns human-readable reasons.
- **`services/exam.py`** — the glue. `_question_for` reuses an objective-specific banked question near the target difficulty or generates one. `submit_answer` updates objective and concept state from the same immutable event.
- **`services/report.py`** — turns state + snapshots into concept and objective mastery, uncertainty, baseline averages, strengths/weaknesses/growth labels, and per-objective histories.
- **`routers/api.py`** — HTTP only; converts errors to status codes (404, 409).
- **`services/classroom.py`** — room lifecycle, code creation, participant linking, common timed question progression (teacher-written or generated), server deadline checks, and classroom report aggregation. Teacher-written questions become one objective each; lesson notes are optional for that path.
- **`frontend/app/page.tsx`** — teacher flow: provide topic/notes and timing/count → lobby with a join code → present shared questions and track submissions → individual reports and recurring missing indicators.
- **`frontend/app/join/page.tsx`** — student join-by-code flow, server-synchronized question/timer polling, and typed or browser-dictated answers.

## 6. Reading the demo output
`python -m scripts.demo` answers the first learning objective correctly and struggles with the other objectives. It prints a compact concept summary, then each objective's AI mastery ± uncertainty beside its keyword-baseline average. Objectives are assessed separately, so a strong answer can improve one part of a concept while another part remains a weakness; review recommendations are triggered by consecutive low scores on that objective.

## 7. Limits and uncertainty (the "document limits" deliverable)
1. **Offline mock ≠ evidence.** Mock LLM and baseline both measure lexical overlap, so they agree by construction. The comparison only means something with a real LLM.
2. **Baseline weaknesses:** penalises paraphrase and synonyms; rewards keyword-stuffing; ignores correctness of relations ("ATP is made *before*/*after*…"); 6 keywords is a thin rubric.
3. **LLM weaknesses (to be measured, not assumed):** grading variance between runs; leniency on fluent-but-wrong answers; sensitivity to phrasing; prompt injection; latency and cost per answer; self-reported `confidence` is not a calibrated probability.
4. **Statistical limits:** with ≤4 answers per objective, uncertainty stays large — the model *should* say so; thresholds are uncalibrated heuristics; no forgetting model; calibration confounded by learner mix.
5. **Scope limits:** when notes are omitted, Gemini uses general knowledge that is not independently verified; one concept per chunk; generated objectives are at most four sentence groups per concept; classroom updates poll rather than use WebSockets; recurring gaps are prompts for teacher review, not validated misconception labels; no auth, room ownership, pause/resume, teacher-authored rubric, or privacy review of stored student answers. Existing historical events are not retroactively assigned to objectives when legacy sessions are upgraded.
6. **Evaluation limits:** a six-answer labelled example set and MAE/correlation harness now exist, but these examples are illustrative, not representative. A larger, independently graded set is needed before comparing production quality or claiming one scorer is better.
   The offline mock run on those six examples produced MAE 0.221 / correlation 0.731 for the mock and MAE 0.389 / correlation 0.333 for the keyword baseline. Since the mock is itself lexical, this result is not evidence about Gemini or semantic grading.
7. **Operational limits:** live Gemini scoring and PostgreSQL have not been tested in this environment. Tables are still initialized using `create_all`; no migrations, authentication, rate limiting, or LLM timeout is implemented.

## 8. Open questions for you
- What authentication, room ownership, and retention controls are required before storing real student answers?
- Should teacher-authored rubrics and expected key points be added alongside optional lesson references?
- Which matters more for the showcase: breadth (all four modules) or a rigorous evaluation of LLM vs baseline?

## 9. Change Log (append newest at the bottom; one line per change + why)
- **S1** Initial backend (all four modules + baseline) with mock LLM; 10 tests; frontend scaffold; docs. Decisions D1–D11 recorded.
- **S2** Flattened the duplicate directory tree, completed and type-checked the frontend flow, validated Gemini outputs with explicit API failures, added a small labelled evaluation harness and Windows/PostgreSQL setup instructions, and upgraded Next.js to a patched release. Live Gemini/PostgreSQL checks remain environment-dependent.
- **S3** Added objective-level learning events, Beta mastery and uncertainty, keyword-baseline comparison, adaptive selection/review, and an expandable teacher dashboard while preserving concept roll-ups. Added objective-specific integration tests and an offline demo; sentence groups are documented as proxies, not validated curriculum skills.
- **S4** Reframed the frontend as a teacher-led classroom-comprehension preview, added browser speech dictation and explicit single-learner scope messaging, and documented the target shared-classroom product and unimplemented requirements in `PRODUCT_VISION.md`.
- **S5** Added teacher-created classroom sessions, join codes, shared timed questions, student join/answer screens, server-side deadline enforcement, participant tracking, and individual/class summary reports. Added LAN setup guidance and lifecycle/timer API tests.
- **S6** Added teacher-written questions with optional lesson notes, a separate objective/report entry per authored question, and Gemini general-knowledge grading when notes are omitted; updated the default Gemini model to a currently supported model and documented grading limits.
