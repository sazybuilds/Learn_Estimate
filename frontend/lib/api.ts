const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(BASE + path, { headers: { "Content-Type": "application/json" }, ...init });
  const body = await r.text();
  if (!r.ok) throw new Error(`${r.status}: ${body || r.statusText}`);
  return JSON.parse(body) as T;
}
const post = <T>(p: string, body: unknown) =>
  call<T>(p, { method: "POST", body: JSON.stringify(body) });

export type Step =
  | {
      action: "question";
      question_id: number;
      concept_id: number;
      objective_id: number;
      objective_name: string;
      objective_text: string;
      text: string;
      reasons: string[];
    }
  | {
      action: "review";
      concept_id: number;
      objective_id: number;
      objective_name: string;
      objective_text: string;
      passage: string;
      reasons: string[];
    }
  | { action: "complete"; reasons: string[] };
export type SourceResult = {
  source_id: number;
  concepts: {
    id: number;
    name: string;
    keywords: string[];
    objective_count: number;
  }[];
};
export type SessionResult = { session_id: number };
export type AnswerResult = {
  event_id: number;
  outcome: "correct" | "partial" | "incorrect";
  llm_score: number;
  llm_confidence: number;
  baseline_score: number;
  strengths: string[];
  gaps: string[];
};
export type ConceptReport = {
  concept_id: number; name: string; label: string; attempts: number; llm_mastery: number; uncertainty: number;
  baseline_mastery: number | null; strengths: string[]; gaps: string[];
  history: { event_id: number; llm: number; baseline: number }[];
  objectives: ObjectiveReport[];
};
export type ObjectiveReport = {
  objective_id: number;
  name: string;
  description: string;
  keywords: string[];
  label: string;
  attempts: number;
  llm_mastery: number;
  uncertainty: number;
  baseline_mastery: number | null;
  strengths: string[];
  gaps: string[];
  history: { event_id: number; llm: number; baseline: number; uncertainty: number }[];
};
export type SessionReport = { session_id: number; status: string; concepts: ConceptReport[] };
export type ClassroomParticipant = {
  session_id: number;
  display_name: string;
  has_submitted: boolean;
};
export type ClassroomState = {
  classroom_id: number;
  join_code: string;
  title: string;
  status: "waiting" | "active" | "complete";
  question_limit: number;
  question_index: number;
  time_limit_seconds: number;
  seconds_remaining: number;
  active_question: { question_id: number; text: string; number: number } | null;
  participant_count: number;
  submitted_count: number;
  participants: ClassroomParticipant[];
};
export type StudentClassroomState = {
  classroom_id: number;
  title: string;
  status: "waiting" | "active" | "complete";
  question_limit: number;
  time_limit_seconds: number;
  seconds_remaining: number;
  active_question: { question_id: number; text: string; number: number } | null;
  has_submitted: boolean;
};
export type ClassroomReport = {
  classroom_id: number;
  title: string;
  join_code: string;
  student_count: number;
  participants: { display_name: string; report: SessionReport }[];
  recurring_gaps: { gap: string; student_count: number }[];
};

export const api = {
  createSource: (title: string, text: string) =>
    post<SourceResult>("/sources", { title, text }),
  createSession: (source_id: number, learner_id: string) =>
    post<SessionResult>("/sessions", { source_id, learner_id }),
  next: (sid: number) => call<Step>(`/sessions/${sid}/next`),
  answer: (sid: number, question_id: number, answer: string, response_ms: number) =>
    post<AnswerResult>(`/sessions/${sid}/answers`, { question_id, answer, response_ms }),
  report: (sid: number) => call<SessionReport>(`/sessions/${sid}/report`),
  createClassroom: (source_id: number, question_limit: number, time_limit_seconds: number) =>
    post<ClassroomState>("/classrooms", { source_id, question_limit, time_limit_seconds }),
  createClassroomWithQuestions: (
    topic: string,
    notes: string,
    questions: string[],
    time_limit_seconds: number,
  ) =>
    post<ClassroomState>("/classrooms", {
      topic,
      notes,
      questions,
      question_limit: questions.length,
      time_limit_seconds,
    }),
  joinClassroom: (join_code: string, display_name: string) =>
    post<{ classroom_id: number; session_id: number; display_name: string; title: string }>(
      "/classrooms/join",
      { join_code, display_name },
    ),
  classroom: (classroom_id: number) =>
    call<ClassroomState>(`/classrooms/${classroom_id}`),
  nextClassroomQuestion: (classroom_id: number) =>
    post<{ status: "active" | "complete"; question_id?: number; number?: number; text?: string }>(
      `/classrooms/${classroom_id}/questions/next`,
      {},
    ),
  studentClassroom: (classroom_id: number, session_id: number) =>
    call<StudentClassroomState>(
      `/classrooms/${classroom_id}/participants/${session_id}`,
    ),
  classroomReport: (classroom_id: number) =>
    call<ClassroomReport>(`/classrooms/${classroom_id}/report`),
};
