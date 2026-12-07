"use client";
import { useRef, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, XAxis, YAxis, Tooltip } from "recharts";
import { api, ConceptReport, Step } from "@/lib/api";

// SCAFFOLD: one page, one state machine (setup -> exam -> report). Split into routes/components as it grows.
export default function Home() {
  const [phase, setPhase] = useState<"setup" | "exam" | "report">("setup");
  const [title, setTitle] = useState("My lecture notes");
  const [text, setText] = useState("");
  const [sid, setSid] = useState(0);
  const [step, setStep] = useState<Step | null>(null);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [report, setReport] = useState<ConceptReport[]>([]);
  const shownAt = useRef(Date.now());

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
    const { session_id } = await api.createSession(src.source_id, "demo-learner");
    setSid(session_id); await advance(session_id);
  });
  const submit = () => run(async () => {
    if (step?.action !== "question") return;
    await api.answer(sid, step.question_id, answer, Date.now() - shownAt.current);
    setAnswer("");
    await advance(sid);
  });

  return (
    <main>
      <h1>Adaptive Exam</h1>
      {error && <p role="alert" style={{ color: "var(--base)" }}>{error}</p>}
      {phase === "setup" && <>
        <p>Turn your study notes into a short adaptive exam. Your notes are used to ground each question.</p>
        <label htmlFor="title">Study topic</label>
        <input id="title" maxLength={200} value={title} onChange={e => setTitle(e.target.value)} />
        <label htmlFor="src">Paste your lecture notes</label>
        <textarea id="src" maxLength={200000} value={text} onChange={e => setText(e.target.value)} />
        <p className="why">{text.length.toLocaleString()} / 200,000 characters · at least 50 required</p>
        <p><button disabled={busy || !title.trim() || text.trim().length < 50} onClick={start}>
          {busy ? "Preparing exam…" : "Start exam"}
        </button></p>
      </>}
      {phase === "exam" && step?.action === "review" && <>
        <h2>Review: {step.objective_name}</h2>
        <p>{step.objective_text}</p>
        <div className="passage">{step.passage}</div>
        <p className="why">{step.reasons.join(" · ")}</p>
        <button disabled={busy} onClick={() => run(() => advance(sid))}>Continue</button>
      </>}
      {phase === "exam" && step?.action === "question" && <>
        <p className="eyebrow">Learning objective: {step.objective_name}</p>
        <h2>{step.text}</h2>
        <p className="why">Focus: {step.objective_text}</p>
        <label htmlFor="answer">Your answer</label>
        <textarea id="answer" maxLength={5000} value={answer} onChange={e => setAnswer(e.target.value)} />
        <p className="why">Why this question: {step.reasons.join("; ")}</p>
        <button disabled={busy || !answer.trim()} onClick={submit}>{busy ? "Scoring…" : "Submit answer"}</button>
      </>}
      {error && phase === "exam" && sid > 0 &&
        <p><button disabled={busy} onClick={() => run(() => advance(sid))}>Retry loading the next step</button></p>}
      {phase === "report" && <>
        <h2>Teacher mastery report</h2>
        <p className="why">
          Estimates are grouped by concept and broken down into assessable learning objectives.
          <span className="ai"> Blue</span> is the AI estimate; <span className="base">rust</span> is
          the keyword baseline. Uncertainty is shown separately; AI scores are estimates, not ground truth.
        </p>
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
          setPhase("setup"); setStep(null); setAnswer(""); setReport([]); setSid(0); setError("");
        }}>Start another exam</button>
      </>}
    </main>
  );
}
