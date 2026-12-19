"use client";

import { useEffect, useRef, useState } from "react";
import VoiceAnswer from "@/components/VoiceAnswer";
import { api, StudentClassroomState } from "@/lib/api";

export default function StudentJoin() {
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [classroomId, setClassroomId] = useState<number | null>(null);
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [classroom, setClassroom] = useState<StudentClassroomState | null>(null);
  const [answer, setAnswer] = useState("");
  const [submittedQuestion, setSubmittedQuestion] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lastQuestionId = useRef<number | null>(null);
  const shownAt = useRef(Date.now());

  useEffect(() => {
    if (classroomId === null || sessionId === null) return;
    let active = true;
    const refresh = async () => {
      try {
        const current = await api.studentClassroom(classroomId, sessionId);
        if (!active) return;
        const questionId = current.active_question?.question_id ?? null;
        if (questionId !== lastQuestionId.current) {
          lastQuestionId.current = questionId;
          shownAt.current = Date.now();
          setAnswer("");
          setSubmittedQuestion(null);
        }
        setClassroom(current);
      } catch (requestError) {
        if (active) setError(String(requestError));
      }
    };
    void refresh();
    const interval = window.setInterval(() => void refresh(), 1000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [classroomId, sessionId]);

  async function join() {
    setBusy(true);
    setError("");
    try {
      const joined = await api.joinClassroom(code.trim(), name.trim());
      setClassroomId(joined.classroom_id);
      setSessionId(joined.session_id);
    } catch (requestError) {
      setError(String(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function submitAnswer() {
    if (!classroom?.active_question || sessionId === null) return;
    setBusy(true);
    setError("");
    try {
      await api.answer(
        sessionId,
        classroom.active_question.question_id,
        answer.trim(),
        Date.now() - shownAt.current,
      );
      setSubmittedQuestion(classroom.active_question.question_id);
    } catch (requestError) {
      setError(String(requestError));
    } finally {
      setBusy(false);
    }
  }

  const hasSubmitted = Boolean(
    classroom?.has_submitted ||
    (classroom?.active_question && submittedQuestion === classroom.active_question.question_id),
  );
  const canAnswer = Boolean(
    classroom?.status === "active" &&
    classroom.active_question &&
    classroom.seconds_remaining > 0 &&
    !hasSubmitted,
  );

  return (
    <main>
      <header className="masthead">
        <a className="brand text-link" href="/">LEARN / ESTIMATE</a>
        <span className="prototype-badge">STUDENT</span>
      </header>
      <p className="eyebrow">Classroom check-in</p>
      <h1>Share your <span className="headline-accent">thinking.</span></h1>
      {error && <p role="alert" className="error">{error}</p>}

      {classroomId === null && (
        <section className="panel">
          <h2>Join your teacher's session</h2>
          <label htmlFor="join-code">Class join code</label>
          <input
            id="join-code"
            autoCapitalize="characters"
            maxLength={8}
            value={code}
            onChange={event => setCode(event.target.value.toUpperCase())}
          />
          <label htmlFor="student-name">Your name or class-approved alias</label>
          <input
            id="student-name"
            maxLength={100}
            value={name}
            onChange={event => setName(event.target.value)}
          />
          <button disabled={busy || !code.trim() || !name.trim()} onClick={() => void join()}>
            {busy ? "Joining…" : "Join session"}
          </button>
        </section>
      )}

      {classroomId !== null && classroom && classroom.status === "waiting" && (
        <section className="panel">
          <p className="eyebrow">{classroom.title}</p>
          <h2>You're in, {name}.</h2>
          <p>Your teacher will start the first question soon. Keep this page open.</p>
        </section>
      )}

      {classroomId !== null && classroom && classroom.status === "active" && classroom.active_question && (
        <section className="panel">
          <div className="live-heading">
            <p className="eyebrow">Question {classroom.active_question.number} of {classroom.question_limit}</p>
            <div className={`timer ${classroom.seconds_remaining <= 10 ? "timer-warning" : ""}`} role="timer">
              {Math.floor(classroom.seconds_remaining / 60)}:{String(classroom.seconds_remaining % 60).padStart(2, "0")}
            </div>
          </div>
          <h2>{classroom.active_question.text}</h2>
          {canAnswer && (
            <>
              <p>Explain the concept in your own words. Your answer is shared with your teacher.</p>
              <VoiceAnswer value={answer} onChange={setAnswer} disabled={busy || !canAnswer} />
              <button disabled={busy || !answer.trim() || !canAnswer} onClick={() => void submitAnswer()}>
                {busy ? "Submitting…" : "Submit answer"}
              </button>
            </>
          )}
          {hasSubmitted && <p className="success-note" role="status">Answer submitted. Wait for the next question.</p>}
          {!hasSubmitted && classroom.seconds_remaining === 0 &&
            <p className="privacy-note">Time is up. Wait while your teacher moves to the next question.</p>}
        </section>
      )}

      {classroomId !== null && classroom?.status === "complete" && (
        <section className="panel">
          <p className="eyebrow">Session complete</p>
          <h2>Thanks for sharing your thinking.</h2>
          <p>Your teacher can now review the class report.</p>
        </section>
      )}
    </main>
  );
}
