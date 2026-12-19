# Product vision: Learn / Estimate

## Summary

Learn / Estimate helps teachers find out what students understood immediately after a lesson. Instead of relying on multiple-choice recall, a teacher runs a short live check-in with open-ended, conceptual questions. Students respond on their own devices by typing or speaking. AI-assisted analysis turns those answers into evidence a teacher can use to plan the next lesson.

## Users and outcomes

- **Teachers** prepare a focused assessment, set expectations for good answers, run a live session, and identify what to reinforce.
- **Students** join quickly, explain their thinking in their own words, and can choose typing or voice-to-text.
- **Teacher outcome:** understand individual strengths and gaps, recognize sound original reasoning, and identify misconceptions shared across the class.
- **Student outcome:** demonstrate understanding in a low-friction format that values explanation over speed or guessing.

## Core teacher workflow

1. **Prepare:** enter the lesson topic, write up to five conceptual questions or ask AI to generate them from lesson notes, set a time limit per question (typically one to two minutes), and optionally provide reference materials.
2. **Launch:** create a live classroom session and share its unique join code.
3. **Facilitate:** present one question at a time. Students join with the code and submit typed or voice-to-text responses before the time expires.
4. **Review:** end the session and inspect individual learner feedback and class-level patterns.
5. **Adapt:** use recurring misconceptions and unanswered concepts to choose what to reteach or extend.

## Functional requirements

### Session and participation

- A teacher can create, start, pause, resume, and end a classroom session.
- Each active session has a unique, easy-to-share join code. Students can join without creating a full account in the initial classroom flow.
- The teacher can see who has joined and which students have submitted each response.
- Questions are presented in teacher-controlled order, with no more than five questions in a session.

### Questions and responses

- Questions are open-ended and test explanation, application, or conceptual connections rather than simple recall.
- The teacher can set a strict per-question time limit, with a visible countdown for students and a clear submission cutoff.
- Students can submit text or use voice-to-text when supported by their device/browser. The recognized text is visible for review before submission.
- The interface communicates timer state, submission status, and errors accessibly; speech input always has a typed alternative.

### AI evaluation

- Before or during a session, teachers can provide a rubric, expected key points, and optional source/reference material.
- Evaluation distinguishes evidence from supplied references and general knowledge when no reference is supplied. Reports must explain the basis of each judgment and warn that general-knowledge judgments are not independently verified.
- Feedback identifies supported ideas, gaps or misconceptions, and relevant original reasoning. AI confidence/uncertainty is shown and is not presented as ground truth.
- Provider errors are explicit. A failed AI evaluation must not be silently replaced with a success-shaped score.

### Teacher reporting

- Individual views summarize each student's strengths, gaps, and evidence from their answers.
- Class summaries show concepts students understood, recurring misconceptions, and questions or topics that need follow-up.
- Reports support instructional decisions; they are not represented as definitive grades without teacher review.

## Quality, privacy, and accessibility

- Clearly disclose when student answers and teacher materials are sent to an external AI provider.
- Explain that voice recognition processing can depend on the browser/device provider and always offer typed input.
- Minimize personally identifying student data; define access controls and data retention before classroom deployment.
- Provide keyboard-accessible controls, visible focus, screen-reader labels/status, and a non-voice response path.
- Keep timers and submission cutoffs enforced by the server, not only by a student's browser clock.
- Keep the learning experience usable on common mobile and desktop screen sizes.

## Current prototype and gaps

The repository currently implements a local prototype, not the complete live-classroom product:

| Capability | Current state |
|---|---|
| Teacher-oriented topic and optional lesson-note setup | Available |
| Teacher-created room with unique join code | Available |
| Multiple students joining the same live session | Available |
| Shared open-ended questions, up to five per session | Available; teacher-written verbatim or generated from lesson objectives |
| Configurable server-enforced question time limit | Available; 30 seconds to 5 minutes |
| Typed student response | Available |
| Browser speech dictation | Available where the browser provides the Web Speech API; typing remains available |
| AI estimate plus deterministic keyword reference | Available; the mock provider is lexical, not semantic |
| Concept/objective mastery, strengths/gaps, per-learner report | Available |
| Teacher lobby with participant/submission tracking | Available via polling |
| Class report with recurring missing indicators | Available; indicators are not validated misconception labels |
| Teacher-authored questions | Available |
| Teacher-authored rubrics / separate reference collection | Not implemented |
| Explicit, separately attributable comparison to verified general knowledge | Not implemented |
| Authentication, classroom authorization, retention controls | Not implemented |

Students join the same room and receive the same question, but live updates use short polling rather than WebSockets. Gemini grades against supplied lesson notes when present and uses general knowledge otherwise; it does not independently verify its judgments. The mock scorer is lexical. The prototype has no authentication or room ownership, so only test it on a trusted local network. See `SETUP.md` for same-LAN setup, `AGENT_HANDOFF.md` for next priorities, and `MASTER_NOTES.md` for architecture and limitations.

## Product success signals

- Teachers can prepare and launch a check-in quickly, without needing to turn conceptual questions into multiple-choice items.
- Students can join and submit a response within the available time, including on mobile devices.
- Reports make it easy to identify an individual misunderstanding and a misconception shared by several students.
- Teachers can explain why a response received its feedback and what source/rubric informed it.
- The product communicates uncertainty and privacy implications clearly enough that teachers remain in control of instructional decisions.
