export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export interface UserSession {
  user_id: string;
  email: string;
  full_name: string;
  role: "teacher" | "admin";
  must_change_password: boolean;
  access_token: string;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  request_id?: string;
  details?: Record<string, unknown>;
}

export class ApiRequestError extends Error {
  constructor(
    public status: number,
    public data: ApiErrorBody,
    public retryAfter: string | null,
  ) {
    super(data.message);
    this.name = "ApiRequestError";
  }
}

export interface Paginated<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

export interface StudyDocument {
  id: string;
  title: string;
  file_type: "pdf" | "docx" | "txt";
  file_size_bytes: number;
  status: "READY" | "PROCESSING" | "EXTRACTION_FAILED" | "ERROR";
  extraction_error: string | null;
  uploaded_at: string;
  indexed_at: string | null;
}

export interface GenerationJob {
  job_id: string;
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "PARTIAL_FAILED" | "FAILED" | "CANCELLED";
  requested_count: number;
  valid_count: number;
  failed_count: number;
  progress_percent: number;
  error_code: string | null;
  error_message: string | null;
  exam_id: string | null;
  next_retry_at: string | null;
  created_at: string;
  completed_at: string | null;
  document_ids?: string[];
}

export interface ExamSummary {
  id: string;
  title: string;
  total_questions: number;
  review_status: "DRAFT" | "REVIEWED";
  created_at: string;
  updated_at: string;
}

export interface ExamAnswer {
  id: string;
  answer_text: string;
  is_correct: boolean | null;
  option_order: number | null;
  explanation: string | null;
  rubric_json: unknown;
}

export interface ExamSource {
  chunk_id: string;
  evidence_quote: string;
  evidence_start: number;
  evidence_end: number;
  retrieval_score: number | null;
  document_id?: string;
  document_title?: string;
}

export interface SelectedDocument {
  id: string;
  title: string;
}

export interface ExamQuestion {
  id: string;
  order_index: number;
  question_type: "MCQ" | "TRUE_FALSE" | "FILL_BLANK" | "ESSAY";
  ability_level: "trung_binh" | "kha" | "gioi";
  bloom_level: string;
  stem: string;
  answers: ExamAnswer[];
  sources: ExamSource[];
}

export interface ExamDetail extends ExamSummary {
  document_id: string;
  document_ids?: string[];
  selected_documents?: SelectedDocument[];
  job_id: string | null;
  ability_distribution: Record<string, number>;
  questions: ExamQuestion[];
}

export interface Teacher {
  id: string;
  email: string;
  full_name: string;
  role: "teacher";
  must_change_password: boolean;
  created_at: string;
}

const SESSION_KEY = "do_an_tn_session";

function clearLegacySharedSession(): void {
  try {
    window.localStorage.removeItem(SESSION_KEY);
  } catch {
    // Storage can be unavailable in privacy-restricted browser contexts.
  }
}

export function getStoredSession(): UserSession | null {
  if (typeof window === "undefined") return null;
  clearLegacySharedSession();
  try {
    const value = window.sessionStorage.getItem(SESSION_KEY);
    return value ? (JSON.parse(value) as UserSession) : null;
  } catch {
    return null;
  }
}

export function setStoredSession(session: UserSession | null): void {
  if (typeof window === "undefined") return;
  clearLegacySharedSession();
  if (session) window.sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  else window.sessionStorage.removeItem(SESSION_KEY);
}

async function checkResponse(response: Response): Promise<void> {
  if (response.ok) return;
  let data: ApiErrorBody;
  try {
    data = (await response.json()) as ApiErrorBody;
  } catch {
    data = { code: "HTTP_ERROR", message: `Máy chủ phản hồi HTTP ${response.status}.` };
  }
  if (response.status === 401 && ["TOKEN_INVALIDATED", "INVALID_TOKEN"].includes(data.code)) {
    setStoredSession(null);
    if (typeof window !== "undefined") window.dispatchEvent(new Event("session-invalidated"));
  }
  throw new ApiRequestError(response.status, data, response.headers.get("Retry-After"));
}

async function send(path: string, options: RequestInit = {}, customHeaders: Record<string, string> = {}): Promise<Response> {
  const session = getStoredSession();
  const headers = new Headers(options.headers);
  for (const [key, value] of Object.entries(customHeaders)) headers.set(key, value);
  if (!(options.body instanceof FormData) && options.body != null && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (session?.access_token) headers.set("Authorization", `Bearer ${session.access_token}`);
  const response = await fetch(`${API_URL}${path.startsWith("/") ? path : `/${path}`}`, {
    ...options,
    headers,
    cache: "no-store",
  });
  await checkResponse(response);
  return response;
}

export async function apiRequest<T>(path: string, options: RequestInit = {}, customHeaders: Record<string, string> = {}): Promise<T> {
  const response = await send(path, options, customHeaders);
  if (response.status === 204) return null as T;
  return (await response.json()) as T;
}

export async function downloadExam(examId: string, format: "pdf" | "docx"): Promise<void> {
  const response = await send(`/exams/${examId}/export?format=${format}`);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `de_thi_${examId}.${format}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
