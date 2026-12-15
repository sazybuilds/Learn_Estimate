"use client";
import { useRef, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, XAxis, YAxis, Tooltip } from "recharts";
import { api, ConceptReport, Step } from "@/lib/api";

type SpeechResult = { transcript: string; isFinal: boolean };
type SpeechEvent = Event & { resultIndex: number; results: ArrayLike<ArrayLike<SpeechResult>> };
type SpeechRecognitionLike = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: SpeechEvent) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

declare global {
  interface Window {
    SpeechRecognition?: new () => SpeechRecognitionLike;
    webkitSpeechRecognition?: new () => SpeechRecognitionLike;
  }
}

export default function Home() {
  const [phase, setPhase] = useState<"setup" | "exam" | "report">("setup");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [learnerName, setLearnerName] = useState("Student preview");
  const [sid, setSid] = useState(0);
  const [step, setStep] = useState<Step | null>(null);
  const [answer, setAnswer] = useState("");
  const [listening, setListening] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [report, setReport] = useState<ConceptReport[]>([]);
  const shownAt = useRef(Date.now());
  const speechRecognition = useRef<SpeechRecognitionLike | null>(null);

  async function run<T>(fn: () => Promise<T>) {
    setBusy(true); setError("");
    try { return await fn(); } catch (e) { setError(String(e)); } finally { setBusy(false); }
  }
  async function advance(id: number) {
    const s = await api.next(id);
    shownAt.current = Date.now();
    if (s.action === "complete") {
      setReport((await api.report(id)).concepts);
      setPhase("report");
    }
    else { setStep(s); setAnswer(""); setPhase("exam"); }
  }
  const start = () => run(async () => {
    const src = await api.createSource(title.trim(), text.trim());
    const { session_id } = await api.createSession(src.source_id, learnerName.trim());
    setSid(session_id); await advance(session_id);
  });
  const submit = () => run(async () => {
    if (step?.action !== "question") return;
    speechRecognition.current?.stop();
    await api.answer(sid, step.question_id, answer, Date.now() - shownAt.current);
    setAnswer("");
    await advance(sid);
  });

  function toggleDictation() {
    if (listening) {
      speechRecognition.current?.stop();
      return;
    }
    const SpeechRecognition = window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setError("Voice dictation is not supported by this browser. You can type your answer instead.");
      return;
    }
    setError("");
    const recognition = new SpeechRecognition();
    recognition.lang = navigator.language;
    recognition.interimResults = false;
    recognition.continuous = true;
    recognition.onresult = event => {
      const transcript = Array.from(event.results)
        .slice(event.resultIndex)
        .filter(result => result[0]?.isFinal)
        .map(result => result[0].transcript.trim())
        .filter(Boolean)
        .join(" ");
      if (transcript) setAnswer(current => [current.trim(), transcript].filter(Boolean).join(" "));
    };
    recognition.onerror = () => {
      setListening(false);
      setError("Voice dictation stopped unexpectedly. You can continue by typing your answer.");
    };
    recognition.onend = () => setListening(false);
    speechRecognition.current = recognition;
    setListening(true);
    recognition.start();
  }

  return (
    <main>
      <header className="masthead">
        <p className="brand">LEARN / ESTIMATE</p>
        <span className="prototype-badge">CLASSROOM PREVIEW</span>
      </header>
      <h1>See what students <span className="headline-accent">understand.</span></h1>
      <p className="intro">Turn a lesson into a short conceptual check-in, then use evidence from student answers to plan what comes next.</p>
      <ol className="workflow" aria-label="Assessment steps">
        <li className={phase === "setup" ? "current" : ""}><span>01</span> Prepare</li>
        <li className={phase === "exam" ? "current" : ""}><span>02</span> Respond</li>
        <li className={phase === "report" ? "current" : ""}><span>03</span> Reflect</li>
      </ol>
      {error && <p role="alert" style={{ color: "var(--base)" }}>{error}</p>}
      {phase === "setup" && <>
        <section className="panel">
          <div className="section-heading">
            <span className="step-number">01</span>
            <div><h2>Prepare a lesson check-in</h2><p>Questions are grounded in the lesson material you provide.</p></div>
          </div>
          <label htmlFor="title">Lesson topic</label>
          <input id="title" maxLength={200} placeholder="e.g. How ecosystems stay in balance" value={title} onChange={e => setTitle(e.target.value)} />
          <label htmlFor="learner">Student name or anonymous label</label>
          <input id="learner" maxLength={100} value={learnerName} onChange={e => setLearnerName(e.target.value)} />
          <label htmlFor="src">Lesson notes or reference passage</label>
        <textarea id="src" maxLength={200000} value={text} onChange={e => setText(e.target.value)} />
          <p className="why">{text.length.toLocaleString()} / 200,000 characters · at least 50 required</p>
          <p className="privacy-note">Use material you are permitted to process. With Gemini enabled, lesson text and student answers are sent to Google's service.</p>
          <button disabled={busy || !title.trim() || !learnerName.trim() || text.trim().length < 50} onClick={start}>
            {busy ? "Preparing check-in…" : "Prepare check-in"}
          </button>
        </section>
      </>}
      {phase === "exam" && step?.action === "review" && <>
        <p className="eyebrow">Take a moment to revisit this idea</p>
        <h2>{step.objective_name}</h2>
        <p>{step.objective_text}</p>
        <div className="passage">{step.passage}</div>
        <p className="why">{step.reasons.join(" · ")}</p>
        <button disabled={busy} onClick={() => run(() => advance(sid))}>Continue</button>
      </>}
      {phase === "exam" && step?.action === "question" && <>
        <p className="eyebrow">Student response · {learnerName}</p>
        <h2>{step.text}</h2>
        <p className="why">Think it through and explain the idea in your own words.</p>
        <label htmlFor="answer">Explain your thinking</label>
        <textarea id="answer" maxLength={5000} value={answer} onChange={e => setAnswer(e.target.value)} />
        <button className="secondary-button" type="button" disabled={busy} onClick={toggleDictation}>
          {listening ? "Stop dictation" : "Answer by voice"}
        </button>
        {listening && <span className="listening-status" role="status">Listening… speak clearly, then stop dictation.</span>}
        <p className="why">Voice recognition handling depends on your browser. Typing is always available.</p>
        <p className="why">Why this question: {step.reasons.join("; ")}</p>
        <button disabled={busy || !answer.trim()} onClick={submit}>{busy ? "Reviewing answer…" : "Submit response"}</button>
      </>}
      {error && phase === "exam" && sid > 0 &&
        <p><button disabled={busy} onClick={() => run(() => advance(sid))}>Retry loading the next step</button></p>}
      {phase === "report" && <>
        <p className="eyebrow">03 · Teacher insights · {learnerName}</p>
        <h2>What the answers show</h2>
        <p className="why">
          See areas of strength, ideas to revisit, and evidence across the assessed concepts.
          <span className="ai"> Blue</span> is the AI estimate; <span className="base">rust</span> is
          the keyword reference. Uncertainty is shown separately; AI scores are estimates, not ground truth.
        </p>
        <p className="report-caveat">This preview reports on one learner at a time. Shared class sessions and class-wide summaries are not available yet.</p>
        {report.length === 0 && <p>No concepts were assessed in this session.</p>}
        {report.map(c => (
          <section className="row" key={c.concept_id}>
            <h3>{c.name} <span className="label">{c.label.replaceAll("_", " ")}</span></h3>
            <p>
              Concept summary · AI {c.llm_mastery.toFixed(2)} ± {c.uncertainty.toFixed(2)}
              {" · "}baseline {c.baseline_mastery?.toFixed(2) ?? "n/a"} · {c.attempts} attempts
            </p>
            {c.gaps.length > 0 && <p>Missing from your last answer: {c.gaps.join(", ")}</p>}
            {c.history.length > 1 && <div style={{ height: 160 }}><ResponsiveContainer>
              <LineChart data={c.history.map((h, i) => ({ n: i + 1, ...h }))}>
                <CartesianGrid stroke="#CBD0C8" /><XAxis dataKey="n" /><YAxis domain={[0, 1]} /><Tooltip /><Legend />
                <Line dataKey="llm" name="AI" stroke="#3F5E8C" /><Line dataKey="baseline" name="Baseline" stroke="#B5532E" />
              </LineChart></ResponsiveContainer></div>}
            <h4>Learning objectives ({c.objectives.length})</h4>
            {c.objectives.map(objective => (
              <details className="objective" key={objective.objective_id}>
                <summary>
                  <strong>{objective.name}</strong>
                  <span className="label">{objective.label.replaceAll("_", " ")}</span>
                  <span>
                    AI {objective.llm_mastery.toFixed(2)} ± {objective.uncertainty.toFixed(2)}
                    {" · "}baseline {objective.baseline_mastery?.toFixed(2) ?? "n/a"}
                    {" · "}{objective.attempts} attempts
                  </span>
                </summary>
                <p>{objective.description}</p>
                {objective.strengths.length > 0 &&
                  <p>Evidence in your answers: {objective.strengths.join(", ")}</p>}
                {objective.gaps.length > 0 &&
                  <p>Review these indicators: {objective.gaps.join(", ")}</p>}
                {objective.keywords.length > 0 &&
                  <p className="why">Baseline indicators: {objective.keywords.join(", ")}</p>}
                {objective.history.length > 1 && (
                  <div style={{ height: 160 }}>
                    <ResponsiveContainer>
                      <LineChart data={objective.history.map((item, index) => ({ attempt: index + 1, ...item }))}>
                        <CartesianGrid stroke="#CBD0C8" /><XAxis dataKey="attempt" /><YAxis domain={[0, 1]} />
                        <Tooltip /><Legend />
                        <Line dataKey="llm" name="AI mastery" stroke="#3F5E8C" />
                        <Line dataKey="baseline" name="Keyword baseline" stroke="#B5532E" />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </details>
            ))}
          </section>))}
        <button disabled={busy} onClick={() => {
          setPhase("setup"); setStep(null); setAnswer(""); setReport([]); setSid(0); setError(""); setListening(false);
        }}>Prepare another check-in</button>
      </>}
    </main>
  );
}
