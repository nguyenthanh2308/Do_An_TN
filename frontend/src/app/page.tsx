"use client";

import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import {
  AlertCircle, ArrowRight, BookOpen, Check, CheckCircle2, ChevronDown, CircleHelp,
  ClipboardList, Clock3, Copy, Download, FileQuestion, FileText, GraduationCap,
  KeyRound, LayoutDashboard, LoaderCircle, LogOut, Menu, Plus, RefreshCw, Search,
  ShieldCheck, Trash2, UploadCloud, Users, X,
} from "lucide-react";
import {
  ApiRequestError, apiRequest, downloadExam, getStoredSession, setStoredSession,
  type ExamDetail, type ExamQuestion, type ExamSummary, type GenerationJob,
  type Paginated, type StudyDocument, type Teacher, type UserSession,
} from "../lib/api";

type Tab = "overview" | "documents" | "matrix" | "jobs" | "exams" | "admin";
type Notice = { kind: "success" | "error"; text: string } | null;
const TERMINAL = new Set(["SUCCEEDED", "PARTIAL_FAILED", "FAILED", "CANCELLED"]);
const MAX_SOURCE_DOCUMENTS = 20;
const QUESTION_TYPES = [
  { value: "MCQ", label: "Trắc nghiệm", short: "MCQ" },
  { value: "TRUE_FALSE", label: "Đúng / Sai", short: "T/F" },
  { value: "ESSAY", label: "Tự luận", short: "Tự luận" },
] as const;
const LEVELS = [
  { key: "trung_binh", label: "Trung bình", detail: "Remember · Understand", color: "#0f766e" },
  { key: "kha", label: "Khá", detail: "Apply · Analyze", color: "#b7791f" },
  { key: "gioi", label: "Giỏi", detail: "Evaluate · Create", color: "#7c3aed" },
] as const;

function formatDate(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });
}

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(1)} KB` : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiRequestError) return `${error.data.message}${error.data.code ? ` (${error.data.code})` : ""}`;
  return error instanceof Error ? error.message : "Đã xảy ra lỗi không xác định.";
}

function validPassword(value: string): boolean {
  const bytes = new TextEncoder().encode(value).length;
  return value.length >= 12 && value.length <= 72 && bytes >= 12 && bytes <= 72;
}

async function fetchAll<T>(path: string): Promise<T[]> {
  const items: T[] = [];
  for (let page = 1; page <= 100; page++) {
    const result = await apiRequest<Paginated<T>>(`${path}?page=${page}&page_size=100`);
    items.push(...result.items);
    if (items.length >= result.total || result.items.length === 0) break;
  }
  return items;
}

function Badge({ value }: { value: string }) {
  const kind = value === "READY" || value === "SUCCEEDED" || value === "REVIEWED" ? "good"
    : value === "PROCESSING" || value === "RUNNING" || value === "QUEUED" || value === "DRAFT" ? "waiting" : "bad";
  const label: Record<string, string> = {
    READY: "Sẵn sàng", PROCESSING: "Đang xử lý", EXTRACTION_FAILED: "Trích xuất lỗi", ERROR: "Lỗi",
    QUEUED: "Đang chờ", RUNNING: "Đang sinh", SUCCEEDED: "Hoàn thành", PARTIAL_FAILED: "Một phần",
    FAILED: "Thất bại", CANCELLED: "Đã hủy", DRAFT: "Bản nháp", REVIEWED: "Đã duyệt",
  };
  return <span className={`badge badge-${kind}`}><span className="badge-dot" />{label[value] || value}</span>;
}

function EmptyState({ icon, title, text }: { icon: ReactNode; title: string; text: string }) {
  return <div className="empty-state"><div className="empty-icon">{icon}</div><strong>{title}</strong><p>{text}</p></div>;
}

function SectionHeading({ eyebrow, title, description, action }: { eyebrow: string; title: string; description: string; action?: ReactNode }) {
  return <div className="section-heading"><div><span className="eyebrow">{eyebrow}</span><h1>{title}</h1><p>{description}</p></div>{action}</div>;
}

function SourceDocumentSelection({ documents, selectedIds, onChange }: {
  documents: StudyDocument[];
  selectedIds: string[];
  onChange: (ids: string[]) => void;
}) {
  return <fieldset className="source-picker" aria-describedby="source-selection-count">
    <legend>Học liệu nguồn</legend>
    <div className="source-picker-head"><p id="source-selection-count" aria-live="polite">Đã chọn {selectedIds.length}/{MAX_SOURCE_DOCUMENTS} học liệu</p><button className="text-button" type="button" disabled={!selectedIds.length} onClick={() => onChange([])}>Bỏ chọn tất cả</button></div>
    <div className="document-choices">{documents.map((item) => {
      const checked = selectedIds.includes(item.id);
      return <label className={`document-choice ${checked ? "selected" : ""}`} key={item.id}>
        <input type="checkbox" value={item.id} data-document-id={item.id} aria-label={`Chọn học liệu ${item.title}`} checked={checked} disabled={!checked && selectedIds.length >= MAX_SOURCE_DOCUMENTS} onChange={() => onChange(checked ? selectedIds.filter((id) => id !== item.id) : [...selectedIds, item.id])} />
        <span><strong>{item.title}</strong><small>{item.file_type.toUpperCase()} · Sẵn sàng</small></span>
      </label>;
    })}</div>
    {selectedIds.length >= MAX_SOURCE_DOCUMENTS && <p className="help-text">Mỗi đề dùng tối đa {MAX_SOURCE_DOCUMENTS} học liệu. Bỏ chọn một học liệu để chọn thêm.</p>}
  </fieldset>;
}

function QuestionCard({ question, onSave, saving, sourceTitles, legacyDocumentId }: {
  question: ExamQuestion;
  onSave: (question: ExamQuestion, stem: string) => Promise<boolean>;
  saving: boolean;
  sourceTitles: Record<string, string>;
  legacyDocumentId?: string;
}) {
  const [editing, setEditing] = useState(false);
  const [stem, setStem] = useState(question.stem);
  const answer = question.answers.find((item) => item.is_correct) || question.answers[0];
  return <article className="question-card">
    <div className="question-top"><span className="question-number">Câu {question.order_index}</span><div className="question-tags"><span>{QUESTION_TYPES.find((item) => item.value === question.question_type)?.label || question.question_type}</span><span>{question.bloom_level}</span><span>{LEVELS.find((item) => item.key === question.ability_level)?.label}</span></div></div>
    {editing ? <div className="edit-block"><label htmlFor={`stem-${question.id}`}>Phần dẫn câu hỏi</label><textarea id={`stem-${question.id}`} value={stem} onChange={(event) => setStem(event.target.value)} rows={3} /><p className="warning-text"><AlertCircle size={15} /> Sửa nội dung sẽ chuyển đề về DRAFT và cần duyệt lại. Chứng cứ nguồn không tự cập nhật.</p><div className="inline-actions"><button className="btn btn-primary btn-sm" disabled={saving || !stem.trim()} onClick={async () => { if (await onSave(question, stem.trim())) setEditing(false); }}>Lưu thay đổi</button><button className="btn btn-ghost btn-sm" onClick={() => { setStem(question.stem); setEditing(false); }}>Hủy</button></div></div>
      : <div className="question-stem"><p>{question.stem}</p><button className="text-button" onClick={() => setEditing(true)}>Chỉnh sửa phần dẫn</button></div>}
    {question.question_type === "MCQ" ? <div className="option-list">{[...question.answers].sort((a, b) => (a.option_order || 0) - (b.option_order || 0)).map((item, index) => <div key={item.id} className={`option ${item.is_correct ? "option-correct" : ""}`}><span className="option-letter">{String.fromCharCode(65 + index)}</span><span>{item.answer_text}</span>{item.is_correct && <CheckCircle2 size={17} aria-label="Đáp án đúng" />}</div>)}</div>
      : <div className="answer-block"><span className="field-caption">{question.question_type === "ESSAY" ? "Đáp án tham khảo" : "Đáp án"}</span><p>{answer?.answer_text || "Chưa có đáp án"}</p>{answer?.explanation && <p className="muted">Giải thích: {answer.explanation}</p>}{question.question_type === "ESSAY" && answer?.rubric_json != null && <div className="rubric"><span className="field-caption">Rubric gợi ý</span><pre>{JSON.stringify(answer.rubric_json, null, 2)}</pre></div>}</div>}
    <details className="source-details"><summary><BookOpen size={16} /> Xem chứng cứ nguồn ({question.sources.length}) <ChevronDown size={15} /></summary><div className="source-list">{question.sources.length ? question.sources.map((source, index) => <div className="source-item" data-document-id={source.document_id || legacyDocumentId} key={`${source.chunk_id}-${index}`}><div><strong>{source.document_title || sourceTitles[source.document_id || legacyDocumentId || ""] || "Học liệu nguồn cũ"} · Nguồn {index + 1}</strong><span>Chunk {source.chunk_id.slice(0, 8)} · ký tự {source.evidence_start}–{source.evidence_end}</span></div><blockquote>“{source.evidence_quote}”</blockquote></div>) : <p>Chưa có chứng cứ nguồn.</p>}</div></details>
  </article>;
}

export default function Home() {
  const [hydrated, setHydrated] = useState(false);
  const [session, setSession] = useState<UserSession | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [changePasswordOpen, setChangePasswordOpen] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [documents, setDocuments] = useState<StudyDocument[]>([]);
  const [exams, setExams] = useState<ExamSummary[]>([]);
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [selectedExam, setSelectedExam] = useState<ExamDetail | null>(null);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadTitle, setUploadTitle] = useState("");
  const [selectedDocumentIds, setSelectedDocumentIds] = useState<string[]>([]);
  const [questionCount, setQuestionCount] = useState(10);
  const [questionTypes, setQuestionTypes] = useState<string[]>(["MCQ"]);
  const [examProfile, setExamProfile] = useState<"BALANCED" | "THEORY">("BALANCED");
  const [generationMode, setGenerationMode] = useState<"STANDARD" | "FAST">("STANDARD");
  const [distribution, setDistribution] = useState({ trung_binh: 40, kha: 40, gioi: 20 });
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<GenerationJob | null>(null);
  const [jobPollError, setJobPollError] = useState<string | null>(null);
  const [teacherEmail, setTeacherEmail] = useState("");
  const [teacherName, setTeacherName] = useState("");
  const [teacherPassword, setTeacherPassword] = useState("");
  const [resetTeacher, setResetTeacher] = useState<Teacher | null>(null);
  const [resetPassword, setResetPassword] = useState("");

  useEffect(() => {
    const frame = window.requestAnimationFrame(() => {
      setSession(getStoredSession());
      setJobId(sessionStorage.getItem("do_an_tn_job_id"));
      setHydrated(true);
    });
    const onInvalidated = () => { setSession(null); setJob(null); setJobId(null); setSelectedDocumentIds([]); setNotice({ kind: "error", text: "Phiên đăng nhập đã hết hiệu lực. Vui lòng đăng nhập lại." }); };
    window.addEventListener("session-invalidated", onInvalidated);
    return () => { window.cancelAnimationFrame(frame); window.removeEventListener("session-invalidated", onInvalidated); };
  }, []);

  const loadDocuments = useCallback(async () => setDocuments(await fetchAll<StudyDocument>("/documents")), []);
  const loadExams = useCallback(async () => setExams(await fetchAll<ExamSummary>("/exams")), []);
  const loadTeachers = useCallback(async () => setTeachers(await fetchAll<Teacher>("/admin/teachers")), []);
  useEffect(() => {
    if (!session || session.must_change_password) return;
    queueMicrotask(() => {
      Promise.all([loadDocuments(), loadExams(), ...(session.role === "admin" ? [loadTeachers()] : [])]).catch((error) => setNotice({ kind: "error", text: errorMessage(error) }));
    });
  }, [session, loadDocuments, loadExams, loadTeachers]);
  useEffect(() => {
    if (!session || session.must_change_password || !documents.some((item) => item.status === "PROCESSING")) return;
    const timer = window.setInterval(() => loadDocuments().catch(() => undefined), 5000);
    return () => window.clearInterval(timer);
  }, [session, documents, loadDocuments]);
  useEffect(() => {
    if (!session || session.must_change_password || !jobId) return;
    let active = true;
    let timer: number;
    const poll = async () => {
      try {
        const result = await apiRequest<GenerationJob>(`/generation-jobs/${jobId}`);
        if (!active) return;
        setJobPollError(null);
        setJob(result);
        if (TERMINAL.has(result.status)) { await loadExams(); return; }
        timer = window.setTimeout(poll, 3000);
      } catch (error) {
        if (!active) return;
        if (error instanceof ApiRequestError && error.status === 404) { setJobId(null); sessionStorage.removeItem("do_an_tn_job_id"); return; }
        setJobPollError(error instanceof ApiRequestError && error.status === 429
          ? "API đang giới hạn lượt kiểm tra. Hệ thống sẽ tự thử lại."
          : "Không kết nối được backend. Trạng thái bên dưới là lần cập nhật gần nhất; chưa thể xác nhận job còn chạy.");
        const retry = error instanceof ApiRequestError && error.status === 429 ? Number(error.retryAfter) : 0;
        timer = window.setTimeout(poll, Math.max(3000, Number.isFinite(retry) ? retry * 1000 : 3000));
      }
    };
    poll();
    return () => { active = false; window.clearTimeout(timer); };
  }, [session, jobId, loadExams]);

  async function act(key: string, work: () => Promise<void>, success?: string): Promise<boolean> {
    setBusy(key); setNotice(null);
    try { await work(); if (success) setNotice({ kind: "success", text: success }); return true; }
    catch (error) { setNotice({ kind: "error", text: errorMessage(error) }); return false; }
    finally { setBusy(null); }
  }

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await act("login", async () => {
      const result = await apiRequest<UserSession>("/auth/login", { method: "POST", body: JSON.stringify({ email: loginEmail.trim(), password: loginPassword }) });
      setSelectedDocumentIds([]);
      setStoredSession(result); setSession(result); setLoginPassword(""); setTab("overview");
      if (result.must_change_password) setChangePasswordOpen(true);
    });
  }
  function logout() {
    setSelectedDocumentIds([]);
    setStoredSession(null); sessionStorage.removeItem("do_an_tn_job_id"); setSession(null); setSelectedExam(null);
    setDocuments([]); setExams([]); setTeachers([]); setJob(null); setJobId(null); setJobPollError(null); setNotice(null); setChangePasswordOpen(false);
  }
  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!validPassword(newPassword)) { setNotice({ kind: "error", text: "Mật khẩu mới phải dài 12–72 ký tự và 12–72 byte UTF-8." }); return; }
    if (newPassword !== confirmPassword) { setNotice({ kind: "error", text: "Mật khẩu xác nhận không khớp." }); return; }
    await act("password", async () => {
      await apiRequest("/auth/change-password", { method: "POST", body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }) });
      setCurrentPassword(""); setNewPassword(""); setConfirmPassword(""); logout();
      setNotice({ kind: "success", text: "Đã đổi mật khẩu. Vui lòng đăng nhập lại bằng mật khẩu mới." });
    });
  }
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!uploadFile) { setNotice({ kind: "error", text: "Vui lòng chọn tệp học liệu." }); return; }
    if (!/\.(pdf|docx|txt)$/i.test(uploadFile.name) || uploadFile.size > 20 * 1024 * 1024 || uploadFile.size === 0) { setNotice({ kind: "error", text: "Chỉ nhận PDF/DOCX/TXT không rỗng, tối đa 20 MiB." }); return; }
    await act("upload", async () => {
      const form = new FormData(); form.append("file", uploadFile); if (uploadTitle.trim()) form.append("title", uploadTitle.trim());
      await apiRequest("/documents/upload", { method: "POST", body: form });
      setUploadFile(null); setUploadTitle("");
      const input = document.getElementById("upload-file") as HTMLInputElement | null; if (input) input.value = "";
      await loadDocuments();
    }, "Đã nhận học liệu. Hệ thống đang trích xuất và lập chỉ mục.");
  }
  async function createJob(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedDocumentIds.length || selectedDocumentIds.length > MAX_SOURCE_DOCUMENTS || questionTypes.length === 0 || Object.values(distribution).reduce((sum, value) => sum + value, 0) !== 100 || questionCount < 1 || questionCount > 50) { setNotice({ kind: "error", text: "Kiểm tra 1–20 học liệu READY, số câu, dạng câu và tổng tỷ lệ 100%." }); return; }
    if (selectedDocumentIds.some((id) => !documents.some((item) => item.id === id && item.status === "READY"))) { setNotice({ kind: "error", text: "Một học liệu đã chọn không còn sẵn sàng. Hãy làm mới danh sách và chọn lại." }); return; }
    const sourceSelection = selectedDocumentIds.length === 1 ? { document_id: selectedDocumentIds[0] } : { document_ids: selectedDocumentIds };
    const idempotencyKey = crypto.randomUUID();
    await act("job", async () => {
      const result = await apiRequest<{ job_id: string }>("/generation-jobs", { method: "POST", body: JSON.stringify({ ...sourceSelection, question_count: questionCount, ability_distribution: distribution, question_types: questionTypes, exam_profile: examProfile, generation_mode: generationMode, language: "vi" }) }, { "Idempotency-Key": idempotencyKey });
      setJobId(result.job_id); setJob(null); setJobPollError(null); sessionStorage.setItem("do_an_tn_job_id", result.job_id); setTab("jobs");
    }, "Đã tạo tác vụ sinh đề.");
  }
  async function openExam(id: string) {
    await act("exam-detail", async () => { setSelectedExam(await apiRequest<ExamDetail>(`/exams/${id}`)); setTab("exams"); });
  }
  async function updateStem(question: ExamQuestion, stem: string) {
    if (!selectedExam) return false;
    return act(`stem-${question.id}`, async () => {
      const result = await apiRequest<ExamDetail>(`/exams/${selectedExam.id}`, { method: "PUT", body: JSON.stringify({ expected_updated_at: selectedExam.updated_at, questions: [{ id: question.id, stem }] }) });
      setSelectedExam(result); await loadExams();
    }, "Đã lưu. Đề được chuyển về DRAFT và cần duyệt lại.");
  }

  const readyDocuments = documents.filter((item) => item.status === "READY");
  const selectedExamDocuments = selectedExam?.selected_documents?.length ? selectedExam.selected_documents
    : selectedExam ? (selectedExam.document_ids?.length ? selectedExam.document_ids : [selectedExam.document_id]).map((id) => ({ id, title: documents.find((item) => item.id === id)?.title || "Học liệu nguồn cũ" })) : [];
  const sourceTitles = Object.fromEntries([...documents.map((item) => [item.id, item.title]), ...selectedExamDocuments.map((item) => [item.id, item.title])]);
  const totalPercent = Object.values(distribution).reduce((sum, value) => sum + value, 0);
  const sidebar: { id: Tab; label: string; icon: ReactNode }[] = [
    { id: "overview", label: "Tổng quan", icon: <LayoutDashboard size={19} /> },
    { id: "documents", label: "Học liệu", icon: <BookOpen size={19} /> },
    { id: "matrix", label: "Tạo đề thi", icon: <ClipboardList size={19} /> },
    { id: "jobs", label: "Tiến trình", icon: <Clock3 size={19} /> },
    { id: "exams", label: "Soát xét đề", icon: <FileQuestion size={19} /> },
    ...(session?.role === "admin" ? [{ id: "admin" as Tab, label: "Giảng viên", icon: <Users size={19} /> }] : []),
  ];

  if (!hydrated) return <div className="loading-screen"><LoaderCircle className="spin" /> Đang tải ứng dụng…</div>;
  if (!session) return <main className="login-layout"><div className="login-story"><div className="brand"><div className="brand-mark"><GraduationCap size={25} /></div><span>ACADEMIA <small>EXAM STUDIO</small></span></div><div className="login-story-content"><span className="eyebrow light">CÔNG CỤ DÀNH CHO GIẢNG VIÊN</span><h1>Biến học liệu thành<br /><em>đề thi có căn cứ.</em></h1><p>Từ đề cương và bài giảng đến câu hỏi mới, chứng cứ nguồn và bản đề đã kiểm duyệt — trong một quy trình rõ ràng.</p><div className="story-steps"><span>01 · Tải học liệu</span><span>02 · Cấu hình ma trận</span><span>03 · Soát xét & xuất đề</span></div></div><div className="story-foot">Hệ thống sinh đề thi tự động · RAG & Gemini</div></div><div className="login-panel"><div className="login-box"><span className="eyebrow">CHÀO MỪNG TRỞ LẠI</span><h2>Đăng nhập</h2><p>Sử dụng tài khoản do quản trị viên cấp để tiếp tục.</p>{notice && <div className={`notice notice-${notice.kind}`} role="alert">{notice.kind === "error" ? <AlertCircle size={18} /> : <CheckCircle2 size={18} />}{notice.text}</div>}<form onSubmit={login} className="form-stack"><label>Email<input type="email" autoComplete="username" required value={loginEmail} onChange={(event) => setLoginEmail(event.target.value)} placeholder="giangvien@truong.edu.vn" /></label><label>Mật khẩu<input type="password" autoComplete="current-password" required value={loginPassword} onChange={(event) => setLoginPassword(event.target.value)} placeholder="Nhập mật khẩu" /></label><button className="btn btn-primary btn-large" disabled={busy === "login"}>{busy === "login" ? <LoaderCircle className="spin" size={18} /> : <>Đăng nhập <ArrowRight size={18} /></>}</button></form><p className="login-hint"><ShieldCheck size={16} /> Tài khoản được cấp bởi quản trị viên hệ thống.</p></div></div></main>;

  return <div className="app-shell"><aside className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`}><div className="sidebar-brand"><div className="brand-mark"><GraduationCap size={23} /></div><span>ACADEMIA <small>EXAM STUDIO</small></span><button className="mobile-close icon-button" onClick={() => setMobileOpen(false)} aria-label="Đóng menu"><X size={20} /></button></div><div className="sidebar-caption">KHÔNG GIAN LÀM VIỆC</div><nav aria-label="Điều hướng chính">{sidebar.map((item) => <button key={item.id} className={`nav-item ${tab === item.id ? "nav-active" : ""}`} onClick={() => { setTab(item.id); setMobileOpen(false); }}><span>{item.icon}</span>{item.label}{item.id === "jobs" && job && !TERMINAL.has(job.status) && <i className="nav-pulse" />}</button>)}</nav><div className="sidebar-bottom"><div className="sidebar-tip"><CircleHelp size={19} /><p>Câu hỏi được sinh từ học liệu của bạn. Hãy luôn kiểm tra đáp án trước khi duyệt đề.</p></div><div className="sidebar-user"><div className="avatar">{session.full_name.charAt(0).toUpperCase()}</div><div><strong>{session.full_name}</strong><span>{session.role === "admin" ? "Quản trị viên" : "Giảng viên"}</span></div></div></div></aside>
    <div className="main-shell"><header className="topbar"><button className="mobile-menu icon-button" onClick={() => setMobileOpen(true)} aria-label="Mở menu"><Menu size={22} /></button><div className="topbar-path">Không gian làm việc <span>/</span> <strong>{sidebar.find((item) => item.id === tab)?.label}</strong></div><div className="topbar-actions"><span className="role-chip"><ShieldCheck size={15} /> {session.role === "admin" ? "Admin" : "Giảng viên"}</span><button className="icon-button topbar-text" onClick={() => setChangePasswordOpen(true)} title="Đổi mật khẩu"><KeyRound size={18} /><span>Đổi mật khẩu</span></button><button className="icon-button topbar-text" onClick={logout} title="Đăng xuất"><LogOut size={18} /><span>Đăng xuất</span></button></div></header>
      <div className="content-wrap">{notice && <div className={`notice notice-${notice.kind}`} role="alert">{notice.kind === "error" ? <AlertCircle size={18} /> : <CheckCircle2 size={18} />}{notice.text}<button onClick={() => setNotice(null)} aria-label="Đóng thông báo"><X size={16} /></button></div>}
        {session.must_change_password ? <div className="locked-state"><KeyRound size={36} /><h1>Cần đổi mật khẩu lần đầu</h1><p>Tài khoản của bạn chưa thể truy cập các chức năng khác. Đổi mật khẩu tạm thời để tiếp tục.</p><button className="btn btn-primary" onClick={() => setChangePasswordOpen(true)}>Đổi mật khẩu ngay</button></div> : <>
          {tab === "overview" && <><SectionHeading eyebrow="TRANG CHỦ" title={`Xin chào, ${session.full_name.split(" ").slice(-1)[0]}`} description="Theo dõi học liệu, tiến trình sinh đề và các bản đề trong một nơi." action={<button className="btn btn-primary" onClick={() => setTab("matrix")}><Plus size={18} /> Tạo đề mới</button>} /><div className="stat-grid"><div className="stat-card"><BookOpen size={23} /><span>Học liệu sẵn sàng</span><strong>{readyDocuments.length}</strong><small>{documents.length} tài liệu đã tải lên</small></div><div className="stat-card"><FileQuestion size={23} /><span>Đề thi đã tạo</span><strong>{exams.length}</strong><small>{exams.filter((item) => item.review_status === "REVIEWED").length} đề đã duyệt</small></div><div className="stat-card"><Clock3 size={23} /><span>Tác vụ gần nhất</span><strong className="stat-text">{job ? <Badge value={job.status} /> : "Chưa có"}</strong><small>{job ? `${job.valid_count}/${job.requested_count} câu hợp lệ` : "Sẵn sàng để bắt đầu"}</small></div></div><div className="two-column"><div className="card"><div className="card-head"><h2>Quy trình tạo đề</h2><span>3 bước</span></div><div className="workflow-list"><div><span>01</span><div><strong>Chuẩn bị học liệu</strong><p>Tải lên đề cương, bài giảng hoặc giáo trình có thể trích xuất văn bản.</p></div></div><div><span>02</span><div><strong>Thiết lập ma trận</strong><p>Chọn dạng câu hỏi và phân bổ ba mức năng lực theo Bloom.</p></div></div><div><span>03</span><div><strong>Kiểm tra và xuất đề</strong><p>Đối chiếu đáp án với nguồn, duyệt và tải bản đề thi PDF/DOCX.</p></div></div></div></div><div className="card"><div className="card-head"><h2>Đề thi gần đây</h2><button className="text-button" onClick={() => setTab("exams")}>Xem tất cả <ArrowRight size={15} /></button></div>{exams.length ? <div className="recent-list">{exams.slice(0, 4).map((item) => <button key={item.id} onClick={() => openExam(item.id)}><div className="recent-icon"><FileText size={19} /></div><div><strong>{item.title}</strong><span>{item.total_questions} câu · {formatDate(item.created_at)}</span></div><Badge value={item.review_status} /></button>)}</div> : <EmptyState icon={<FileQuestion size={24} />} title="Chưa có đề thi" text="Đề thi được tạo sẽ xuất hiện tại đây." />}</div></div></>}
          {tab === "documents" && <><SectionHeading eyebrow="MODULE 01" title="Quản lý học liệu" description="Tải lên và theo dõi quá trình trích xuất, chia đoạn, lập chỉ mục." action={<span className="header-count">{documents.length} tài liệu</span>} /><div className="card upload-card"><div className="card-head"><div><h2>Tải học liệu mới</h2><p>PDF có lớp chữ, DOCX hoặc TXT · tối đa 20 MiB</p></div><UploadCloud size={28} /></div><form onSubmit={upload} className="upload-form"><label>Tiêu đề học liệu<input value={uploadTitle} onChange={(event) => setUploadTitle(event.target.value)} maxLength={255} placeholder="Ví dụ: Bài giảng Kiến trúc phần mềm" /></label><label>Tệp tài liệu<input id="upload-file" type="file" accept=".pdf,.docx,.txt" onChange={(event) => setUploadFile(event.target.files?.[0] || null)} required /></label><button className="btn btn-primary" disabled={busy === "upload"}>{busy === "upload" ? <LoaderCircle className="spin" size={18} /> : <UploadCloud size={18} />} Tải lên</button></form></div><div className="card table-card"><div className="card-head"><h2>Danh sách học liệu</h2><button className="text-button" onClick={() => act("refresh-docs", loadDocuments)}><RefreshCw size={16} /> Làm mới</button></div>{documents.length ? <div className="table-scroll"><table><thead><tr><th>Tên học liệu</th><th>Định dạng</th><th>Dung lượng</th><th>Trạng thái</th><th>Ngày tải</th><th className="align-right">Thao tác</th></tr></thead><tbody>{documents.map((item) => <tr key={item.id}><td><div className="table-title"><FileText size={19} /><div><strong>{item.title}</strong>{item.extraction_error && <small title={item.extraction_error}>{item.extraction_error}</small>}</div></div></td><td className="uppercase">{item.file_type}</td><td>{formatSize(item.file_size_bytes)}</td><td><Badge value={item.status} /></td><td>{formatDate(item.uploaded_at)}</td><td><div className="row-actions">{["ERROR", "EXTRACTION_FAILED"].includes(item.status) && <button className="btn btn-secondary btn-sm" disabled={busy === `retry-${item.id}`} onClick={() => act(`retry-${item.id}`, async () => { await apiRequest(`/documents/${item.id}/retry-index`, { method: "POST" }); await loadDocuments(); }, "Đã yêu cầu lập chỉ mục lại.")}><RefreshCw size={15} /> Thử lại</button>}<button className="icon-button danger" title="Xóa tài liệu" aria-label={`Xóa ${item.title}`} onClick={() => { if (window.confirm(`Xóa học liệu “${item.title}”? Tài liệu sẽ không còn dùng để tạo đề mới.`)) act(`delete-${item.id}`, async () => { await apiRequest(`/documents/${item.id}`, { method: "DELETE" }); await loadDocuments(); }, "Đã xóa học liệu."); }}><Trash2 size={17} /></button></div></td></tr>)}</tbody></table></div> : <EmptyState icon={<BookOpen size={24} />} title="Chưa có học liệu" text="Tải tài liệu đầu tiên để bắt đầu quy trình tạo đề." />}</div></>}
          {tab === "matrix" && <><SectionHeading eyebrow="MODULE 02" title="Cấu hình đề thi" description="Chọn nguồn học liệu, số câu và tỷ lệ năng lực. Câu hỏi mới sẽ được sinh từ nguồn đã chọn." /><form onSubmit={createJob} className="matrix-grid"><div className="card"><div className="card-head"><h2>01 · Nguồn và quy mô</h2><BookOpen size={20} /></div><div className="form-stack"><SourceDocumentSelection documents={readyDocuments} selectedIds={selectedDocumentIds} onChange={setSelectedDocumentIds} />{!readyDocuments.length && <p className="help-text">Chưa có học liệu READY. Hãy tải lên và đợi lập chỉ mục hoàn tất.</p>}<label>Chế độ tạo đề<select value={generationMode} onChange={(event) => { const mode = event.target.value as "STANDARD" | "FAST"; setGenerationMode(mode); setDistribution(mode === "FAST" ? { trung_binh: 50, kha: 30, gioi: 20 } : { trung_binh: 40, kha: 40, gioi: 20 }); }}><option value="STANDARD">Theo ma trận tùy chỉnh</option><option value="FAST">Tạo nhanh — có câu Giỏi (50/30/20)</option></select></label>{generationMode === "FAST" && <p className="help-text">50% Trung bình (Remember/Understand), 30% Khá (Apply/Analyze), 20% Giỏi (Evaluate/Create tùy dạng câu). Vẫn kiểm chứng đáp án và nguồn; tốc độ phụ thuộc dịch vụ model.</p>}<label>Số câu hỏi <span className="label-note">1–50 câu</span><input type="number" min={1} max={50} value={questionCount} onChange={(event) => setQuestionCount(Number(event.target.value))} required /></label><label>Cách ra đề<select value={examProfile} onChange={(event) => setExamProfile(event.target.value as "BALANCED" | "THEORY")}><option value="BALANCED">Khái niệm → vận dụng / bài tập khi có căn cứ</option><option value="THEORY">Môn lý thuyết: khái niệm → so sánh / phân tích / đánh giá</option></select></label><p className="help-text">Tỷ lệ Bloom bên dưới vẫn quyết định số câu ở từng mức. Hệ thống chỉ tạo bài tập khi học liệu đủ quy tắc và dữ kiện.</p></div><div className="form-divider" /><h3>Dạng câu hỏi</h3><div className="type-grid">{QUESTION_TYPES.map((item) => <label key={item.value} className={`type-choice ${questionTypes.includes(item.value) ? "selected" : ""}`}><input type="checkbox" checked={questionTypes.includes(item.value)} onChange={() => setQuestionTypes((current) => current.includes(item.value) ? current.filter((value) => value !== item.value) : [...current, item.value])} /><span><Check size={14} /></span><div><strong>{item.label}</strong><small>{item.short}</small></div></label>)}</div></div><div className="card"><div className="card-head"><h2>02 · Ma trận năng lực</h2><ClipboardList size={20} /></div><p className="card-intro">Điều chỉnh tỷ lệ cho từng mức. Tổng ba mức phải bằng 100% mới có thể tạo tác vụ.</p><div className="slider-list">{LEVELS.map((level) => <div className="slider-item" key={level.key}><div><strong>{level.label}</strong><span>{level.detail}</span><b style={{ color: level.color }}>{distribution[level.key]}%</b></div><input type="range" disabled={generationMode === "FAST"} min={0} max={100} step={5} value={distribution[level.key]} style={{ accentColor: level.color }} onChange={(event) => setDistribution((current) => ({ ...current, [level.key]: Number(event.target.value) }))} aria-label={`Tỷ lệ ${level.label}`} /></div>)}</div><div className={`distribution-total ${totalPercent === 100 ? "total-valid" : "total-invalid"}`}><div><span>Tổng phân bổ</span><strong>{totalPercent}%</strong></div><div className="distribution-track"><span style={{ width: `${Math.min(100, totalPercent)}%` }} /></div><small>{totalPercent === 100 ? "Ma trận hợp lệ · Sẵn sàng tạo đề" : `Cần ${totalPercent < 100 ? "thêm" : "giảm"} ${Math.abs(100 - totalPercent)}%`}</small></div><button className="btn btn-primary btn-large full-width" disabled={busy === "job" || totalPercent !== 100 || !selectedDocumentIds.length || selectedDocumentIds.length > MAX_SOURCE_DOCUMENTS || !questionTypes.length || questionCount < 1 || questionCount > 50}>{busy === "job" ? <LoaderCircle className="spin" size={18} /> : <Plus size={18} />} Tạo tác vụ sinh đề</button><p className="help-text centered">Đề mới bắt đầu ở trạng thái DRAFT và cần giảng viên soát xét.</p></div></form></>}
          {tab === "jobs" && jobPollError && <div className="notice notice-error" role="alert"><AlertCircle size={18} />{jobPollError}</div>}
          {tab === "jobs" && <><SectionHeading eyebrow="MODULE 03" title="Tiến trình sinh đề" description="Theo dõi tác vụ gần nhất; trạng thái tự cập nhật mỗi 3 giây khi đang xử lý." />{job ? <div className="card job-card"><div className="job-header"><div className="job-icon"><LoaderCircle size={24} className={TERMINAL.has(job.status) ? "" : "spin"} /></div><div><span className="eyebrow">TÁC VỤ SINH ĐỀ</span><h2>Job #{job.job_id.slice(0, 8)}</h2><p>Khởi tạo {formatDate(job.created_at)}</p></div><Badge value={job.status} /></div><div className="job-progress-top"><strong>{job.status === "CANCELLED" ? "Tiến độ lúc hủy" : "Tiến độ xử lý"}</strong><strong>{job.progress_percent}%</strong></div><div className="progress-track"><div style={{ width: `${Math.max(0, Math.min(100, job.progress_percent))}%` }} /></div><div className="job-counts"><div><strong>{job.requested_count}</strong><span>Câu yêu cầu</span></div><div><strong>{job.valid_count}</strong><span>Câu hợp lệ</span></div><div><strong>{job.failed_count}</strong><span>Câu thất bại</span></div></div>{job.error_code && <div className="job-error"><AlertCircle size={18} /><div><strong>{job.error_code}</strong><p>{job.error_message || "Tác vụ gặp sự cố. Có thể kiểm tra kết quả đã lưu và thử lại khi phù hợp."}</p></div></div>}<div className="job-footer"><span>{TERMINAL.has(job.status) ? `Kết thúc ${formatDate(job.completed_at)}` : "Đang cập nhật tự động…"}</span><div>{["QUEUED", "RUNNING"].includes(job.status) && <button className="btn btn-secondary" disabled={busy === "cancel"} onClick={() => act("cancel", async () => { await apiRequest(`/generation-jobs/${job.job_id}/cancel`, { method: "POST" }); setJob(await apiRequest<GenerationJob>(`/generation-jobs/${job.job_id}`)); }, "Đã gửi yêu cầu hủy tác vụ.")}>Hủy tác vụ</button>}{TERMINAL.has(job.status) && job.exam_id && <button className="btn btn-primary" onClick={() => openExam(job.exam_id!)}>Mở đề thi <ArrowRight size={17} /></button>}</div></div></div> : <EmptyState icon={<Clock3 size={28} />} title="Chưa có tác vụ nào" text="Tạo đề thi từ ma trận Bloom để theo dõi tiến trình tại đây." />}</>}
          {tab === "exams" && <><SectionHeading eyebrow="MODULE 04" title="Soát xét & xuất đề" description="Kiểm tra nội dung, đáp án và nguồn trước khi xác nhận duyệt đề." action={selectedExam && <button className="btn btn-secondary" onClick={() => setSelectedExam(null)}>← Danh sách đề</button>} />{selectedExam ? <><div className="card exam-detail-head"><div><span className="eyebrow">ĐỀ THI · {formatDate(selectedExam.created_at)}</span><h2>{selectedExam.title}</h2><p>{selectedExam.questions.length} câu hỏi · Mã đề {selectedExam.id.slice(0, 8)}</p><p className="exam-source-documents">Học liệu: {selectedExamDocuments.map((item) => item.title).join(" · ")}</p></div><Badge value={selectedExam.review_status} /><div className="exam-toolbar">{selectedExam.review_status === "DRAFT" ? <button className="btn btn-primary" disabled={busy === "review" || selectedExam.questions.length === 0} onClick={() => { if (window.confirm("Bạn đã kiểm tra nội dung, đáp án và chứng cứ của từng câu hỏi?")) act("review", async () => { const result = await apiRequest<ExamDetail>(`/exams/${selectedExam.id}/review`, { method: "POST", body: JSON.stringify({ expected_updated_at: selectedExam.updated_at }) }); setSelectedExam(result); await loadExams(); }, "Đã duyệt đề thi."); }}><CheckCircle2 size={17} /> Xác nhận duyệt đề</button> : <><button className="btn btn-secondary" disabled={busy === "export-docx"} onClick={() => act("export-docx", () => downloadExam(selectedExam.id, "docx"))}><Download size={17} /> Tải đề thi DOCX</button><button className="btn btn-secondary" disabled={busy === "export-pdf"} onClick={() => act("export-pdf", () => downloadExam(selectedExam.id, "pdf"))}><Download size={17} /> Tải đề thi PDF</button></>}</div></div>{selectedExam.review_status === "DRAFT" && <div className="info-banner"><AlertCircle size={19} /> Bản nháp chưa thể xuất file. Hãy kiểm tra từng đáp án, mức Bloom và chứng cứ nguồn trước khi duyệt.</div>}<div className="question-list">{selectedExam.questions.length ? selectedExam.questions.map((question) => <QuestionCard key={`${question.id}-${question.stem}`} question={question} saving={busy === `stem-${question.id}`} onSave={updateStem} sourceTitles={sourceTitles} legacyDocumentId={selectedExamDocuments.length <= 1 ? selectedExam.document_id : undefined} />) : <EmptyState icon={<FileQuestion size={24} />} title="Đề chưa có câu hỏi" text="Kiểm tra trạng thái job sinh đề và thử lại khi cần." />}</div></> : <div className="card table-card"><div className="card-head"><h2>Danh sách đề thi</h2><button className="text-button" onClick={() => act("refresh-exams", loadExams)}><RefreshCw size={16} /> Làm mới</button></div>{exams.length ? <div className="table-scroll"><table><thead><tr><th>Tên đề thi</th><th>Số câu</th><th>Trạng thái</th><th>Cập nhật</th><th className="align-right">Thao tác</th></tr></thead><tbody>{exams.map((item) => <tr key={item.id}><td><div className="table-title"><FileQuestion size={19} /><strong>{item.title}</strong></div></td><td>{item.total_questions}</td><td><Badge value={item.review_status} /></td><td>{formatDate(item.updated_at)}</td><td><div className="row-actions"><button className="btn btn-secondary btn-sm" onClick={() => openExam(item.id)}><Search size={15} /> Xem</button><button className="icon-button" title="Sao chép đề" aria-label={`Sao chép ${item.title}`} onClick={() => act(`clone-${item.id}`, async () => { const copy = await apiRequest<ExamSummary>(`/exams/${item.id}/copy`, { method: "POST" }); await loadExams(); await openExam(copy.id); }, "Đã sao chép đề ở trạng thái DRAFT.")}><Copy size={17} /></button><button className="icon-button danger" title="Xóa đề" aria-label={`Xóa ${item.title}`} onClick={() => { if (window.confirm(`Xóa vĩnh viễn đề “${item.title}” và các câu hỏi liên quan?`)) act(`delete-exam-${item.id}`, async () => { await apiRequest(`/exams/${item.id}`, { method: "DELETE" }); await loadExams(); }, "Đã xóa đề thi."); }}><Trash2 size={17} /></button></div></td></tr>)}</tbody></table></div> : <EmptyState icon={<FileQuestion size={24} />} title="Chưa có đề thi" text="Đề sau khi sinh sẽ xuất hiện để bạn soát xét." />}</div>}</>}
          {tab === "admin" && session.role === "admin" && <><SectionHeading eyebrow="MODULE 05 · CHỈ ADMIN" title="Quản trị giảng viên" description="Cấp tài khoản và đặt lại mật khẩu tạm thời cho giảng viên." /><div className="card admin-create"><div className="card-head"><h2>Cấp tài khoản mới</h2><Users size={21} /></div><form className="admin-form" onSubmit={(event) => { event.preventDefault(); if (!validPassword(teacherPassword)) { setNotice({ kind: "error", text: "Mật khẩu tạm thời phải dài 12–72 ký tự và 12–72 byte UTF-8." }); return; } act("create-teacher", async () => { await apiRequest("/admin/teachers", { method: "POST", body: JSON.stringify({ email: teacherEmail.trim(), full_name: teacherName.trim(), temporary_password: teacherPassword }) }); setTeacherEmail(""); setTeacherName(""); setTeacherPassword(""); await loadTeachers(); }, "Đã cấp tài khoản. Hãy chuyển mật khẩu tạm thời cho giảng viên qua kênh riêng."); }}><label>Email<input type="email" required value={teacherEmail} onChange={(event) => setTeacherEmail(event.target.value)} placeholder="giangvien@truong.edu.vn" /></label><label>Họ và tên<input required maxLength={255} value={teacherName} onChange={(event) => setTeacherName(event.target.value)} placeholder="Nguyễn Văn A" /></label><label>Mật khẩu tạm thời<input type="password" required minLength={12} maxLength={72} value={teacherPassword} onChange={(event) => setTeacherPassword(event.target.value)} placeholder="12–72 ký tự / byte UTF-8" /></label><button className="btn btn-primary" disabled={busy === "create-teacher"}><Plus size={17} /> Cấp tài khoản</button></form><p className="help-text">Không có đăng ký công khai. Giảng viên phải đổi mật khẩu ở lần đăng nhập đầu tiên.</p></div><div className="card table-card"><div className="card-head"><h2>Danh sách giảng viên</h2><button className="text-button" onClick={() => act("refresh-teachers", loadTeachers)}><RefreshCw size={16} /> Làm mới</button></div>{teachers.length ? <div className="table-scroll"><table><thead><tr><th>Giảng viên</th><th>Email</th><th>Đổi mật khẩu lần đầu</th><th>Ngày tạo</th><th className="align-right">Thao tác</th></tr></thead><tbody>{teachers.map((item) => <tr key={item.id}><td><strong>{item.full_name}</strong></td><td>{item.email}</td><td>{item.must_change_password ? <span className="badge badge-waiting">Chưa đổi</span> : <span className="badge badge-good">Đã đổi</span>}</td><td>{formatDate(item.created_at)}</td><td className="align-right"><button className="btn btn-secondary btn-sm" onClick={() => { setResetTeacher(item); setResetPassword(""); }}><KeyRound size={15} /> Đặt lại mật khẩu</button></td></tr>)}</tbody></table></div> : <EmptyState icon={<Users size={24} />} title="Chưa có giảng viên" text="Dùng biểu mẫu phía trên để cấp tài khoản đầu tiên." />}</div></>}
        </>}</div>
    </div>
    {(changePasswordOpen || session.must_change_password) && <div className="modal-backdrop"><div className="modal" role="dialog" aria-modal="true" aria-labelledby="password-title"><div className="modal-top"><div className="modal-icon"><KeyRound size={22} /></div>{!session.must_change_password && <button className="icon-button" onClick={() => setChangePasswordOpen(false)} aria-label="Đóng"><X size={19} /></button>}</div><h2 id="password-title">{session.must_change_password ? "Đổi mật khẩu lần đầu" : "Đổi mật khẩu"}</h2><p>{session.must_change_password ? "Bạn cần thay mật khẩu tạm thời trước khi sử dụng hệ thống." : "Sau khi đổi, bạn cần đăng nhập lại bằng mật khẩu mới."}</p>{notice?.kind === "error" && <div className="notice notice-error" role="alert"><AlertCircle size={17} />{notice.text}</div>}<form onSubmit={changePassword} className="form-stack"><label>Mật khẩu hiện tại<input type="password" autoComplete="current-password" required value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} /></label><label>Mật khẩu mới<input type="password" autoComplete="new-password" required minLength={12} maxLength={72} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} placeholder="12–72 ký tự / byte UTF-8" /></label><label>Xác nhận mật khẩu mới<input type="password" autoComplete="new-password" required value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /></label><button className="btn btn-primary btn-large" disabled={busy === "password"}>{busy === "password" ? <LoaderCircle className="spin" size={18} /> : <KeyRound size={18} />} Lưu mật khẩu mới</button></form>{session.must_change_password && <button className="text-button modal-logout" onClick={logout}>Đăng xuất</button>}</div></div>}
    {resetTeacher && session.role === "admin" && !session.must_change_password && <div className="modal-backdrop"><div className="modal" role="dialog" aria-modal="true" aria-labelledby="reset-title"><div className="modal-top"><div className="modal-icon"><KeyRound size={22} /></div><button className="icon-button" onClick={() => setResetTeacher(null)} aria-label="Đóng"><X size={19} /></button></div><h2 id="reset-title">Đặt lại mật khẩu</h2><p>Giảng viên <strong>{resetTeacher.full_name}</strong> sẽ phải đổi mật khẩu sau lần đăng nhập tiếp theo.</p><form className="form-stack" onSubmit={(event) => { event.preventDefault(); if (!validPassword(resetPassword)) { setNotice({ kind: "error", text: "Mật khẩu tạm thời phải dài 12–72 ký tự và 12–72 byte UTF-8." }); return; } act("reset-teacher", async () => { await apiRequest(`/admin/teachers/${resetTeacher.id}/reset-password`, { method: "POST", body: JSON.stringify({ temporary_password: resetPassword }) }); setResetTeacher(null); setResetPassword(""); await loadTeachers(); }, "Đã đặt lại mật khẩu. Token cũ của giảng viên không còn hiệu lực."); }}><label>Mật khẩu tạm thời mới<input type="password" required minLength={12} maxLength={72} value={resetPassword} onChange={(event) => setResetPassword(event.target.value)} /></label><button className="btn btn-primary btn-large" disabled={busy === "reset-teacher"}>Xác nhận đặt lại</button></form></div></div>}
  </div>;
}
