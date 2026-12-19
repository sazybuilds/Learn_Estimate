"use client";

import { useEffect, useState } from "react";
import { api, ClassroomReport, ClassroomState } from "@/lib/api";

export default function TeacherHome() {
  const [phase, setPhase] = useState<"prepare" | "lobby" | "active" | "report">("prepare");
  const [topic, setTopic] = useState("");
  const [notes, setNotes] = useState("");
  const [questionMode, setQuestionMode] = useState<"teacher" | "generated">("teacher");
  const [teacherQuestions, setTeacherQuestions] = useState(["", ""]);
  const [questionLimit, setQuestionLimit] = useState(2);
  const [timeLimit, setTimeLimit] = useState(120);
  const [classroom, setClassroom] = useState<ClassroomState | null>(null);
  const [classReport, setClassReport] = useState<ClassroomReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!classroom || (phase !== "lobby" && phase !== "active")) return;
    let active = true;
    const refresh = async () => {
      try {
        const updated = await api.classroom(classroom.classroom_id);
        if (!active) return;
        setClassroom(updated);
        if (updated.status === "complete") {
          const result = await api.classroomReport(updated.classroom_id);
          if (!active) return;
          setClassReport(result);
          setPhase("report");
        }
      } catch (requestError) {
        if (active) setError(String(requestError));
      }
    };
    void refresh();
    const interval = window.setInterval(() => void refresh(), 1500);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [classroom?.classroom_id, phase]);

  async function createClassroom() {
    setBusy(true);
    setError("");
    try {
      let created: ClassroomState;
      if (questionMode === "teacher") {
        created = await api.createClassroomWithQuestions(
          topic.trim(),
          notes.trim(),
          teacherQuestions.slice(0, questionLimit).map(question => question.trim()),
          timeLimit,
        );
      } else {
        const source = await api.createSource(topic.trim(), notes.trim());
        created = await api.createClassroom(source.source_id, questionLimit, timeLimit);
      }
      setClassroom(created);
      setPhase("lobby");
    } catch (requestError) {
      setError(String(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function nextQuestion() {
    if (!classroom) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.nextClassroomQuestion(classroom.classroom_id);
      if (result.status === "complete") {
        const finalReport = await api.classroomReport(classroom.classroom_id);
        setClassReport(finalReport);
        setClassroom(await api.classroom(classroom.classroom_id));
        setPhase("report");
      } else {
        setClassroom(await api.classroom(classroom.classroom_id));
        setPhase("active");
      }
    } catch (requestError) {
      setError(String(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function copyJoinCode() {
    if (!classroom) return;
    try {
      await navigator.clipboard.writeText(classroom.join_code);
    } catch (requestError) {
      setError(`Could not copy the join code: ${String(requestError)}`);
    }
  }

  const canAdvance = Boolean(
    classroom &&
    (classroom.status === "waiting" ||
      classroom.submitted_count >= classroom.participant_count ||
      classroom.seconds_remaining === 0),
  );
  const finishing = Boolean(classroom && classroom.question_index >= classroom.question_limit);
  const questionsReady = teacherQuestions
    .slice(0, questionLimit)
    .every(question => Boolean(question.trim()));
  const canCreate = Boolean(
    topic.trim() &&
      (questionMode === "teacher"
        ? questionsReady
        : notes.trim().length >= 50),
  );

  return (
    <main>
      <header className="masthead">
        <p className="brand">LEARN / ESTIMATE</p>
        <a className="text-link" href="/join">Join as a student</a>
      </header>
      <p className="eyebrow">Teacher workspace</p>
      <h1>Make understanding <span className="headline-accent">visible.</span></h1>
      <p className="intro">Run a short, live check-in and see what your class understood after the lesson.</p>
      {error && <p role="alert" className="error">{error}</p>}

      {phase === "prepare" && (
        <section className="panel">
          <div className="section-heading">
            <span className="step-number">01</span>
            <div>
              <h2>Prepare a classroom session</h2>
              <p>Write your own questions or have AI generate them from lesson notes.</p>
            </div>
          </div>
          <label htmlFor="topic">Lesson topic</label>
          <input
            id="topic"
            maxLength={200}
            placeholder="e.g. How ecosystems stay in balance"
            value={topic}
            onChange={event => setTopic(event.target.value)}
          />
          <label htmlFor="question-mode">Question author</label>
          <select
            id="question-mode"
            value={questionMode}
            onChange={event => {
              const mode = event.target.value;
              if (mode === "teacher" || mode === "generated") setQuestionMode(mode);
            }}
          >
            <option value="teacher">I will write the questions</option>
            <option value="generated">Generate questions from lesson notes</option>
          </select>
          <label htmlFor="notes">Lesson notes or reference passage {questionMode === "teacher" ? "(optional)" : ""}</label>
          <textarea
            id="notes"
            maxLength={200000}
            value={notes}
            onChange={event => setNotes(event.target.value)}
          />
          <p className="why">
            {notes.length.toLocaleString()} / 200,000 characters
            {questionMode === "generated" ? " · at least 50 required to generate questions" : ""}
          </p>
          <div className="settings-grid">
            <div>
              <label htmlFor="question-limit">Number of questions</label>
              <select
                id="question-limit"
                value={questionLimit}
                onChange={event => {
                  const count = Number(event.target.value);
                  setQuestionLimit(count);
                  setTeacherQuestions(current =>
                    Array.from({ length: count }, (_, index) => current[index] ?? ""),
                  );
                }}
              >
                {[1, 2, 3, 4, 5].map(count => <option key={count} value={count}>{count}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="time-limit">Time per question</label>
              <select
                id="time-limit"
                value={timeLimit}
                onChange={event => setTimeLimit(Number(event.target.value))}
              >
                {[60, 90, 120, 180, 300].map(seconds =>
                  <option key={seconds} value={seconds}>{seconds / 60} min</option>,
                )}
              </select>
            </div>
          </div>
          {questionMode === "teacher" && (
            <div className="question-fields">
              {Array.from({ length: questionLimit }, (_, index) => (
                <div key={index}>
                  <label htmlFor={`teacher-question-${index}`}>Your question {index + 1}</label>
                  <textarea
                    id={`teacher-question-${index}`}
                    maxLength={1000}
                    rows={2}
                    value={teacherQuestions[index] ?? ""}
                    onChange={event =>
                      setTeacherQuestions(current =>
                        current.map((question, questionIndex) =>
                          questionIndex === index ? event.target.value : question,
                        ),
                      )
                    }
                  />
                </div>
              ))}
            </div>
          )}
          <p className="privacy-note">
            Gemini grades against your notes when provided. Without notes, it uses the topic, your question,
            and general knowledge, which may be wrong. Student answers and supplied notes are sent to Google
            when Gemini is enabled. The offline mock is lexical, not semantic.
          </p>
          <button
            disabled={busy || !canCreate}
            onClick={() => void createClassroom()}
          >
            {busy ? "Creating session…" : "Create classroom session"}
          </button>
        </section>
      )}

      {phase === "lobby" && classroom && (
        <section className="panel">
          <p className="eyebrow">Waiting room · {classroom.title}</p>
          <h2>Invite students to join</h2>
          <p>On their own device, students should open this app and choose “Join as a student.”</p>
          <div className="join-code-card">
            <span>CLASS JOIN CODE</span>
            <strong>{classroom.join_code}</strong>
            <button className="secondary-button" onClick={() => void copyJoinCode()}>Copy code</button>
          </div>
          <h3>Students here <span className="label">{classroom.participant_count}</span></h3>
          {classroom.participants.length === 0
            ? <p className="why">Waiting for students to enter the code…</p>
            : <ul className="participant-list">
                {classroom.participants.map(participant =>
                  <li key={participant.session_id}>{participant.display_name}<span>Joined</span></li>,
                )}
              </ul>}
          <p className="why">Questions: {classroom.question_limit} · Time limit: {classroom.time_limit_seconds / 60} min each</p>
          <button
            disabled={busy || classroom.participant_count === 0}
            onClick={() => void nextQuestion()}
          >
            {busy ? "Starting…" : "Start first question"}
          </button>
        </section>
      )}

      {phase === "active" && classroom?.active_question && (
        <section className="panel">
          <div className="live-heading">
            <p className="eyebrow">Question {classroom.question_index} of {classroom.question_limit}</p>
            <div className={`timer ${classroom.seconds_remaining <= 10 ? "timer-warning" : ""}`} role="timer">
              {Math.floor(classroom.seconds_remaining / 60)}:{String(classroom.seconds_remaining % 60).padStart(2, "0")}
            </div>
          </div>
          <h2>{classroom.active_question.text}</h2>
          <p className="why">Students are answering on their own devices. Answers submitted: {classroom.submitted_count} / {classroom.participant_count}</p>
          <ul className="participant-list">
            {classroom.participants.map(participant =>
              <li key={participant.session_id}>
                {participant.display_name}
                <span className={participant.has_submitted ? "submitted" : ""}>
                  {participant.has_submitted ? "Submitted" : "Thinking"}
                </span>
              </li>,
            )}
          </ul>
          <button
            disabled={busy || !canAdvance}
            onClick={() => void nextQuestion()}
          >
            {busy ? "Loading…" : finishing ? "End session and view report" : "Next question"}
          </button>
          {!canAdvance && <p className="why">Wait for everyone to answer or for the timer to end.</p>}
        </section>
      )}

      {phase === "report" && classReport && (
        <>
          <section className="panel">
            <p className="eyebrow">Teacher report · {classReport.title}</p>
            <h2>Classroom check-in complete</h2>
            <p>{classReport.student_count} student{classReport.student_count === 1 ? "" : "s"} participated · join code {classReport.join_code}</p>
            <h3>Recurring missing indicators</h3>
            {classReport.recurring_gaps.length === 0
              ? <p className="why">No repeated gaps were identified across multiple students.</p>
              : <ul className="gap-list">
                  {classReport.recurring_gaps.map(item =>
                    <li key={item.gap}><strong>{item.gap}</strong><span>{item.student_count} students</span></li>,
                  )}
                </ul>}
            <p className="why">These indicators come from the lesson-grounded grader and are prompts for teacher review, not definitive misconception labels.</p>
          </section>
          {classReport.participants.map(participant => (
            <section className="panel student-report" key={participant.report.session_id}>
              <h3>{participant.display_name}</h3>
              {participant.report.concepts.map(concept => (
                <div className="student-concept" key={concept.concept_id}>
                  <h4>{concept.name} <span className="label">{concept.label.replaceAll("_", " ")}</span></h4>
                  <p>Estimated understanding: {concept.llm_mastery.toFixed(2)} ± {concept.uncertainty.toFixed(2)}</p>
                  {concept.strengths.length > 0 && <p>Evidence of understanding: {concept.strengths.join(", ")}</p>}
                  {concept.gaps.length > 0 && <p>Consider revisiting: {concept.gaps.join(", ")}</p>}
                  {concept.objectives.map(objective => (
                    <div className="student-concept" key={objective.objective_id}>
                      <h4>{objective.name} <span className="label">{objective.label.replaceAll("_", " ")}</span></h4>
                      {objective.attempts > 0 && (
                        <p>Question-level understanding: {objective.llm_mastery.toFixed(2)} ± {objective.uncertainty.toFixed(2)}</p>
                      )}
                      {objective.strengths.length > 0 && <p>Evidence in this answer: {objective.strengths.join(", ")}</p>}
                      {objective.gaps.length > 0 && <p>Gaps in this answer: {objective.gaps.join(", ")}</p>}
                    </div>
                  ))}
                </div>
              ))}
            </section>
          ))}
          <button onClick={() => window.location.reload()}>Prepare another classroom session</button>
        </>
      )}
    </main>
  );
}
