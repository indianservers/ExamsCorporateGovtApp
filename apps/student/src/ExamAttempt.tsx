import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Circle,
  Clock3,
  CloudOff,
  Expand,
  FileCheck2,
  Flag,
  ListChecks,
  LoaderCircle,
  LockKeyhole,
  Menu,
  MonitorCheck,
  RotateCcw,
  Send,
  ShieldCheck,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Badge,
  Button,
  Card,
  Input,
  Modal,
  PageHeader,
  useAuth,
  useToast,
} from "@exam/shared-ui";

type Envelope<T> = { data: T; message: string };
type ExamItem = {
  assignment_public_id: string;
  exam: { title: string; code: string; description: string };
  duration_minutes: number;
  available_from: string;
  available_until: string;
  max_attempts: number;
  attempts_used: number;
  availability: string;
  active_attempt_public_id: string | null;
  policies: any;
};
type PaletteItem = {
  public_id: string;
  sequence_number: number;
  visited: boolean;
  answered: boolean;
  marked_for_review: boolean;
  current: boolean;
  section_public_id: string | null;
};
type Question = {
  public_id: string;
  display_sequence: number;
  question_type: string;
  question_text: string;
  formatted_content: string | null;
  image_url: string | null;
  marks: string;
  section: { title: string } | null;
  options: {
    public_id: string;
    option_text: string;
    option_image_url: string | null;
    displayed_sequence: number;
  }[];
  selected_option_ids: string[];
  is_marked_for_review: boolean;
  save_version: number;
};
type AttemptData = {
  attempt: {
    public_id: string;
    attempt_number: number;
    exam: { title: string; code: string };
    status: string;
    started_at: string;
    last_saved_at: string | null;
  };
  timer: {
    server_time: string;
    attempt_end_at: string;
    remaining_seconds: number;
    attempt_status: string;
  };
  policies: any;
  announcements?: { message: string; sent_at: string }[];
  current_question: Question | null;
  palette: PaletteItem[];
  summary: {
    total: number;
    answered: number;
    unanswered: number;
    not_visited: number;
    marked_for_review: number;
  };
  attempt_session_token?: string;
  resumed?: boolean;
};
const id = () => crypto.randomUUID();
const deviceId = () => {
  let value = localStorage.getItem("exam-device-id");
  if (!value) {
    value = `device-${crypto.randomUUID()}`;
    localStorage.setItem("exam-device-id", value);
  }
  return value;
};
const attemptHeaders = (attemptId: string) => ({
  "X-Attempt-Token": localStorage.getItem(`attempt-token:${attemptId}`) || "",
  "X-Device-ID": deviceId(),
});
const openQueue = () =>
  new Promise<IDBDatabase>((resolve, reject) => {
    const req = indexedDB.open("exam-offline-queue", 1);
    req.onupgradeneeded = () =>
      req.result.createObjectStore("pending", { keyPath: "key" });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
const queueSave = async (item: any) => {
  const db = await openQueue();
  db.transaction("pending", "readwrite").objectStore("pending").put(item);
};
const pendingSaves = async (attemptId: string) => {
  const db = await openQueue();
  return new Promise<any[]>((resolve, reject) => {
    const req = db.transaction("pending").objectStore("pending").getAll();
    req.onsuccess = () =>
      resolve(req.result.filter((x: any) => x.attemptId === attemptId));
    req.onerror = () => reject(req.error);
  });
};
const removeSave = async (key: string) => {
  const db = await openQueue();
  db.transaction("pending", "readwrite").objectStore("pending").delete(key);
};

export function ExamsPage() {
  const { api } = useAuth();
  const nav = useNavigate();
  const exams = useQuery({
    queryKey: ["assigned-exams"],
    queryFn: async () =>
      (await api.get<Envelope<{ items: ExamItem[] }>>("/student/exams")).data
        .data.items,
    refetchInterval: 30000,
  });
  const items = exams.data || [];
  const available = items.filter((x) =>
    ["available", "in_progress"].includes(x.availability),
  );
  const upcoming = items.filter((x) => x.availability === "upcoming");
  const complete = items.filter((x) => x.availability === "completed");
  return (
    <>
      <PageHeader
        eyebrow="Secure assessments"
        title="Assigned examinations"
        description="Exam availability and attempt validity are calculated from server time."
      />
      <div className="stats-grid student-exam-stats">
        <Card>
          <Clock3 />
          <div>
            <small>Available now</small>
            <strong>{available.length}</strong>
          </div>
        </Card>
        <Card>
          <ListChecks />
          <div>
            <small>Upcoming</small>
            <strong>{upcoming.length}</strong>
          </div>
        </Card>
        <Card>
          <CheckCircle2 />
          <div>
            <small>Completed</small>
            <strong>{complete.length}</strong>
          </div>
        </Card>
      </div>
      <div className="exam-card-grid">
        {items.map((item) => (
          <Card key={item.assignment_public_id} className="assigned-exam-card">
            <div className="exam-card-top">
              <Badge
                tone={
                  item.availability === "available" ||
                  item.availability === "in_progress"
                    ? "success"
                    : item.availability === "upcoming"
                      ? "warning"
                      : "neutral"
                }
              >
                {item.availability.replaceAll("_", " ")}
              </Badge>
              <code>{item.exam.code}</code>
            </div>
            <h2>{item.exam.title}</h2>
            <p>{item.exam.description}</p>
            <dl>
              <div>
                <dt>Duration</dt>
                <dd>{item.duration_minutes} minutes</dd>
              </div>
              <div>
                <dt>Window closes</dt>
                <dd>{new Date(item.available_until).toLocaleString()}</dd>
              </div>
              <div>
                <dt>Attempts</dt>
                <dd>
                  {item.attempts_used} / {item.max_attempts}
                </dd>
              </div>
            </dl>
            {item.availability === "in_progress" ? (
              <Button
                onClick={() => nav(`/exams/${item.assignment_public_id}`)}
              >
                <RotateCcw size={16} />
                Resume securely
              </Button>
            ) : (
              <Button
                disabled={item.availability !== "available"}
                onClick={() => nav(`/exams/${item.assignment_public_id}`)}
              >
                <ShieldCheck size={16} />
                Open pre-exam checks
              </Button>
            )}
          </Card>
        ))}
        {!items.length && !exams.isLoading && (
          <Card className="empty-card">
            <ListChecks />
            <h2>No exams assigned</h2>
            <p>
              Your examination authority has not assigned an active assessment.
            </p>
          </Card>
        )}
      </div>
    </>
  );
}

export function PreExamPage() {
  const { assignmentId } = useParams();
  const { api } = useAuth();
  const { notify } = useToast();
  const nav = useNavigate();
  const [step, setStep] = useState(0);
  const [accepted, setAccepted] = useState(false);
  const [identity, setIdentity] = useState(false);
  const [declaration, setDeclaration] = useState(false);
  const [checks, setChecks] = useState<any>(null);
  const q = useQuery({
    queryKey: ["exam-preflight", assignmentId],
    queryFn: async () =>
      (await api.get<Envelope<any>>(`/student/exams/${assignmentId}/preflight`))
        .data.data,
  });
  useEffect(() => {
    if (step === 2)
      setChecks({
        online: navigator.onLine,
        javascript: true,
        browser: !!window.fetch,
        screen: window.innerWidth >= 320,
        fullscreen: !!document.documentElement.requestFullscreen,
        storage: (() => {
          try {
            localStorage.setItem("_exam_check", "1");
            localStorage.removeItem("_exam_check");
            return true;
          } catch {
            return false;
          }
        })(),
        clock: q.data
          ? Math.abs(Date.now() - new Date(q.data.server_time).getTime()) <
            120000
          : false,
      });
  }, [step, q.data]);
  const start = useMutation({
    mutationFn: async () =>
      api.post<Envelope<AttemptData>>(`/student/exams/${assignmentId}/start`, {
        device_id: deviceId(),
        instructions_accepted: accepted,
        declaration_accepted: declaration,
        identity_confirmed: identity,
        request_id: id(),
      }),
    onSuccess: (r) => {
      const data = r.data.data;
      localStorage.setItem(
        `attempt-token:${data.attempt.public_id}`,
        data.attempt_session_token || "",
      );
      nav(`/attempts/${data.attempt.public_id}`, { replace: true });
    },
    onError: (e: any) =>
      notify(
        e.response?.data?.message || "The exam could not be started",
        "error",
      ),
  });
  const titles = [
    "Exam details",
    "Instructions",
    "System readiness",
    "Identity confirmation",
    "Declaration",
    "Start confirmation",
  ];
  const data = q.data;
  if (!data) return <Card>Loading secure exam details…</Card>;
  const canNext =
    step === 1
      ? accepted
      : step === 3
        ? !data.policies.identity_confirmation_required || identity
        : step === 4
          ? declaration
          : true;
  return (
    <>
      <PageHeader
        eyebrow={`Pre-exam · Step ${step + 1} of 6`}
        title={titles[step]}
        description="Complete these checks before the server creates your timed attempt."
      />
      <div className="preexam-layout">
        <Card className="preexam-steps">
          {titles.map((title, i) => (
            <div
              key={title}
              className={i === step ? "active" : i < step ? "done" : ""}
            >
              <span>{i < step ? <Check size={15} /> : i + 1}</span>
              <strong>{title}</strong>
            </div>
          ))}
        </Card>
        <Card className="preexam-panel">
          {step === 0 && (
            <div className="preexam-copy">
              <Badge tone={data.can_start ? "success" : "warning"}>
                {data.can_start ? "Available now" : "Not currently available"}
              </Badge>
              <h2>{data.exam.title}</h2>
              <p>{data.exam.description}</p>
              <dl>
                <div>
                  <dt>Duration</dt>
                  <dd>{data.duration_minutes} minutes</dd>
                </div>
                <div>
                  <dt>Available until</dt>
                  <dd>{new Date(data.available_until).toLocaleString()}</dd>
                </div>
                <div>
                  <dt>Device policy</dt>
                  <dd>
                    {data.policies.single_device_only
                      ? "One device"
                      : "Multiple devices permitted"}
                  </dd>
                </div>
              </dl>
            </div>
          )}
          {step === 1 && (
            <div className="preexam-copy">
              <h2>Examination instructions</h2>
              <div className="instruction-box">
                {data.exam.instructions ||
                  "Follow all instructions issued by your examination authority."}
              </div>
              <label className="declaration-check">
                <input
                  type="checkbox"
                  checked={accepted}
                  onChange={(e) => setAccepted(e.target.checked)}
                />
                <span>
                  <strong>I have read the instructions</strong>
                  <small>
                    I understand that the timer and submission deadline are
                    controlled by the server.
                  </small>
                </span>
              </label>
            </div>
          )}
          {step === 2 && checks && (
            <div className="readiness-grid">
              {Object.entries(checks).map(([key, value]) => (
                <div key={key} className={value ? "ready" : "warning"}>
                  {value ? <CheckCircle2 /> : <AlertTriangle />}
                  <span>
                    <strong>{key.replaceAll("_", " ")}</strong>
                    <small>
                      {value
                        ? "Ready"
                        : key === "screen" || key === "fullscreen"
                          ? "Warning — you may continue"
                          : "Required capability unavailable"}
                    </small>
                  </span>
                </div>
              ))}
            </div>
          )}
          {step === 3 && (
            <div className="preexam-copy">
              <LockKeyhole size={35} />
              <h2>
                {data.policies.identity_confirmation_required
                  ? "Confirm your identity"
                  : "No additional identity check"}
              </h2>
              <p>
                {data.policies.identity_confirmation_required
                  ? "Confirm that you are the assigned candidate and your registered identity details are correct."
                  : "This examination does not require an additional identity confirmation."}
              </p>
              {data.policies.identity_confirmation_required && (
                <label className="declaration-check">
                  <input
                    type="checkbox"
                    checked={identity}
                    onChange={(e) => setIdentity(e.target.checked)}
                  />
                  <span>
                    <strong>I confirm my identity</strong>
                    <small>
                      I am the candidate assigned to this assessment.
                    </small>
                  </span>
                </label>
              )}
            </div>
          )}
          {step === 4 && (
            <div className="preexam-copy">
              <ShieldCheck size={35} />
              <h2>Candidate declaration</h2>
              <p>
                I will complete this examination independently and understand
                that browser focus events may be recorded as warnings, not
                definitive proof of misconduct.
              </p>
              <label className="declaration-check">
                <input
                  type="checkbox"
                  checked={declaration}
                  onChange={(e) => setDeclaration(e.target.checked)}
                />
                <span>
                  <strong>I accept this declaration</strong>
                  <small>
                    My answers will be saved to the examination server.
                  </small>
                </span>
              </label>
            </div>
          )}
          {step === 5 && (
            <div className="start-confirm">
              <FileCheck2 size={44} />
              <h2>Ready to begin?</h2>
              <p>
                Once started, the {data.duration_minutes}-minute server timer
                continues through refreshes, connection interruptions, and
                browser closure.
              </p>
              {data.active_attempt_public_id && (
                <Badge tone="warning">
                  An existing attempt will be resumed
                </Badge>
              )}
              <Button
                disabled={!data.can_start || start.isPending}
                onClick={async () => {
                  if (data.policies.full_screen_required)
                    try {
                      await document.documentElement.requestFullscreen?.();
                    } catch {}
                  start.mutate();
                }}
              >
                {start.isPending ? (
                  <LoaderCircle className="spin" />
                ) : (
                  <ShieldCheck />
                )}
                {data.active_attempt_public_id
                  ? "Resume attempt"
                  : "Start examination"}
              </Button>
            </div>
          )}
          <div className="preexam-actions">
            <Button
              variant="secondary"
              disabled={step === 0}
              onClick={() => setStep((s) => s - 1)}
            >
              <ArrowLeft size={16} />
              Back
            </Button>
            {step < 5 && (
              <Button disabled={!canNext} onClick={() => setStep((s) => s + 1)}>
                Continue
                <ArrowRight size={16} />
              </Button>
            )}
          </div>
        </Card>
      </div>
    </>
  );
}

export function AttemptPage() {
  const { attemptId } = useParams();
  const { api } = useAuth();
  const { notify } = useToast();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [remaining, setRemaining] = useState(0);
  const [connection, setConnection] = useState(
    navigator.onLine ? "online" : "offline",
  );
  const [saveState, setSaveState] = useState<"saved" | "saving" | "offline">(
    "saved",
  );
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [submitOpen, setSubmitOpen] = useState(false);
  const [integrityWarning, setIntegrityWarning] = useState("");
  const [receipt, setReceipt] = useState<any>(null);
  const deadline = useRef(0);
  const wasFullscreen = useRef(Boolean(document.fullscreenElement));
  const attempt = useQuery({
    queryKey: ["attempt", attemptId],
    queryFn: async () =>
      (
        await api.get<Envelope<AttemptData>>(`/student/attempts/${attemptId}`, {
          headers: attemptHeaders(attemptId!),
        })
      ).data.data,
    refetchInterval: 15000,
    retry: false,
  });
  useEffect(() => {
    if (attempt.data) {
      deadline.current =
        Date.now() + attempt.data.timer.remaining_seconds * 1000;
      setRemaining(attempt.data.timer.remaining_seconds);
      if (["submitted", "auto_submitted"].includes(attempt.data.attempt.status))
        void api
          .get(`/student/attempts/${attemptId}/receipt`, {
            headers: attemptHeaders(attemptId!),
          })
          .then((r) => setReceipt(r.data.data));
    }
  }, [attempt.data, api, attemptId]);
  useEffect(() => {
    const timer = setInterval(
      () =>
        setRemaining(
          Math.max(0, Math.ceil((deadline.current - Date.now()) / 1000)),
        ),
      1000,
    );
    return () => clearInterval(timer);
  }, []);
  const report = async (event_type: string, metadata?: any) => {
    try {
      await api.post(
        `/student/attempts/${attemptId}/events`,
        { event_type, metadata },
        { headers: attemptHeaders(attemptId!) },
      );
    } catch {}
  };
  useEffect(() => {
    const visible = () => {
      if (document.hidden) {
        void report("tab_hidden");
      } else {
        setIntegrityWarning(
          "You left the examination tab. This focus change has been recorded for review.",
        );
        void report("tab_visible");
      }
    };
    const fullscreen = () => {
      if (document.fullscreenElement) {
        wasFullscreen.current = true;
        setIntegrityWarning("");
        void report("full_screen_entered");
      } else if (wasFullscreen.current) {
        wasFullscreen.current = false;
        setIntegrityWarning(
          "Full-screen mode was exited. This event has been recorded; return to full screen to continue securely.",
        );
        void report("full_screen_exited");
      }
    };
    const offline = () => {
      setConnection("offline");
      setSaveState("offline");
      void report("network_disconnected");
    };
    const online = () => {
      setConnection("online");
      void report("network_reconnected");
      void retryPending();
    };
    document.addEventListener("visibilitychange", visible);
    document.addEventListener("fullscreenchange", fullscreen);
    window.addEventListener("offline", offline);
    window.addEventListener("online", online);
    if (navigator.onLine) void retryPending();
    return () => {
      document.removeEventListener("visibilitychange", visible);
      document.removeEventListener("fullscreenchange", fullscreen);
      window.removeEventListener("offline", offline);
      window.removeEventListener("online", online);
    };
  }, [attemptId]);
  const retryPending = async () => {
    for (const item of await pendingSaves(attemptId!)) {
      try {
        await api.put(item.url, item.payload, {
          headers: attemptHeaders(attemptId!),
        });
        await removeSave(item.key);
        setSaveState("saved");
        void qc.invalidateQueries({ queryKey: ["attempt", attemptId] });
      } catch {
        setSaveState("offline");
      }
    }
  };
  const save = async (selected: string[], marked: boolean, version: number) => {
    const question = attempt.data?.current_question;
    if (!question) return;
    const payload = {
      selected_option_ids: selected,
      is_marked_for_review: marked,
      save_version: version,
      request_id: id(),
    };
    const key = `${attemptId}:${question.public_id}`;
    const url = `/student/attempts/${attemptId}/questions/${question.public_id}/answer`;
    setSaveState(navigator.onLine ? "saving" : "offline");
    try {
      const r = await api.put(url, payload, {
        headers: attemptHeaders(attemptId!),
      });
      setSaveState("saved");
      qc.setQueryData(["attempt", attemptId], (old: AttemptData | undefined) =>
        old
          ? {
              ...old,
              current_question: {
                ...old.current_question!,
                selected_option_ids: selected,
                is_marked_for_review: marked,
                save_version: r.data.data.acknowledgement.save_version,
              },
            }
          : old,
      );
      await removeSave(key);
      void qc.invalidateQueries({ queryKey: ["attempt", attemptId] });
    } catch (e: any) {
      if (!navigator.onLine || !e.response) {
        await queueSave({ key, attemptId, url, payload });
        setSaveState("offline");
        notify("Answer queued locally and will retry when online", "error");
      } else {
        notify(e.response?.data?.message || "Answer was not saved", "error");
        void qc.invalidateQueries({ queryKey: ["attempt", attemptId] });
      }
    }
  };
  const navigateQuestion = async (publicId: string) => {
    try {
      await api.post(
        `/student/attempts/${attemptId}/navigate`,
        { attempt_question_public_id: publicId },
        { headers: attemptHeaders(attemptId!) },
      );
      setPaletteOpen(false);
      void qc.invalidateQueries({ queryKey: ["attempt", attemptId] });
    } catch (e: any) {
      notify(
        e.response?.data?.message || "Navigation is not permitted",
        "error",
      );
    }
  };
  const submit = useMutation({
    mutationFn: () =>
      api.post(
        `/student/attempts/${attemptId}/submit`,
        { confirmed: true, request_id: id() },
        { headers: attemptHeaders(attemptId!) },
      ),
    onSuccess: (r) => {
      setReceipt(r.data.data);
      setSubmitOpen(false);
    },
    onError: (e: any) =>
      notify(e.response?.data?.message || "Submission failed", "error"),
  });
  const data = attempt.data;
  const question = data?.current_question;
  const clock = `${String(Math.floor(remaining / 60)).padStart(2, "0")}:${String(remaining % 60).padStart(2, "0")}`;
  const currentIndex = data?.palette.findIndex((x) => x.current) ?? -1;
  if (receipt)
    return (
      <main className="receipt-page">
        <Card>
          <CheckCircle2 />
          <Badge tone="success">Submission confirmed</Badge>
          <h1>{receipt.exam_title}</h1>
          <p>Your answers are locked. Keep this receipt for your records.</p>
          <dl>
            <div>
              <dt>Receipt number</dt>
              <dd>{receipt.receipt_number}</dd>
            </div>
            <div>
              <dt>Attempt ID</dt>
              <dd>{receipt.attempt_public_id}</dd>
            </div>
            <div>
              <dt>Attempt number</dt>
              <dd>{receipt.attempt_number}</dd>
            </div>
            <div>
              <dt>Candidate</dt>
              <dd>
                {receipt.student_name} · {receipt.student_code}
              </dd>
            </div>
            <div>
              <dt>Submitted</dt>
              <dd>{new Date(receipt.submitted_at).toLocaleString()}</dd>
            </div>
            <div>
              <dt>Submission type</dt>
              <dd>{receipt.submission_type}</dd>
            </div>
            <div>
              <dt>Result status</dt>
              <dd>{receipt.result_status?.replaceAll("_", " ")}</dd>
            </div>
          </dl>
          <div className="result-actions">
            <Button variant="secondary" onClick={() => window.print()}>
              <FileCheck2 size={16} />
              Print receipt
            </Button>
            <Button onClick={() => nav("/", { replace: true })}>
              Return to dashboard
            </Button>
          </div>
        </Card>
      </main>
    );
  if (!data || !question)
    return (
      <main className="attempt-loading">
        <LoaderCircle className="spin" />
        <h1>Restoring secure attempt</h1>
        <p>Question order and timer are being retrieved from the server.</p>
      </main>
    );
  const choose = (optionId: string) => {
    const multiple = question.question_type === "multiple_correct";
    const selected = multiple
      ? question.selected_option_ids.includes(optionId)
        ? question.selected_option_ids.filter((x) => x !== optionId)
        : [...question.selected_option_ids, optionId]
      : [optionId];
    void save(selected, question.is_marked_for_review, question.save_version);
  };
  const next = data.palette[currentIndex + 1];
  const previous = data.palette[currentIndex - 1];
  return (
    <main className="exam-attempt">
      <header className="attempt-header">
        <div>
          <small>
            {data.attempt.exam.code} · {question.section?.title || "General"}
          </small>
          <strong>{data.attempt.exam.title}</strong>
        </div>
        <div
          className={remaining < 300 ? "attempt-timer danger" : "attempt-timer"}
        >
          <Clock3 />
          <span>{clock}</span>
          <small>Server time remaining</small>
        </div>
        <div className="attempt-status">
          <span className={connection}>
            <Wifi size={16} />
            {connection}
          </span>
          <span className={saveState}>
            <CloudOff size={16} />
            {saveState}
          </span>
          <Button
            variant="danger"
            onClick={() => {
              setSubmitOpen(true);
              void report("submission_opened");
            }}
          >
            <Send size={15} />
            Submit
          </Button>
        </div>
      </header>
      {data.announcements?.[0] && (
        <div className="attempt-announcement" role="status">
          <ShieldCheck />
          <div>
            <strong>Invigilator announcement</strong>
            <span>{data.announcements[0].message}</span>
          </div>
          <small>
            {new Date(data.announcements[0].sent_at).toLocaleTimeString()}
          </small>
        </div>
      )}
      {integrityWarning && (
        <div className="attempt-warning" role="alert">
          <AlertTriangle />
          <div>
            <strong>Examination integrity notice</strong>
            <span>
              {integrityWarning} This notice is not an automatic misconduct
              decision.
            </span>
          </div>
          <Button
            variant="secondary"
            onClick={() => {
              setIntegrityWarning("");
              void document.documentElement.requestFullscreen?.();
            }}
          >
            <Expand size={15} />
            Return to full screen
          </Button>
          <button
            aria-label="Dismiss integrity notice"
            onClick={() => setIntegrityWarning("")}
          >
            <X size={18} />
          </button>
        </div>
      )}
      <div className="attempt-body">
        <section className="question-stage">
          <div className="question-kicker">
            <span>
              Question {question.display_sequence} of {data.summary.total}
            </span>
            <Badge>{question.section?.title || "General"}</Badge>
            <strong>{question.marks} mark(s)</strong>
          </div>
          <h1>{question.question_text}</h1>
          {question.image_url && (
            <img
              className="attempt-question-image"
              src={question.image_url}
              alt="Question"
            />
          )}
          <div className="attempt-options">
            {question.options.map((option, i) => (
              <button
                key={option.public_id}
                className={
                  question.selected_option_ids.includes(option.public_id)
                    ? "selected"
                    : ""
                }
                onClick={() => choose(option.public_id)}
              >
                <span>{String.fromCharCode(65 + i)}</span>
                <div>
                  <strong>{option.option_text}</strong>
                  {option.option_image_url && (
                    <img src={option.option_image_url} alt="Option" />
                  )}
                </div>
                {question.selected_option_ids.includes(option.public_id) ? (
                  <CheckCircle2 />
                ) : (
                  <Circle />
                )}
              </button>
            ))}
          </div>
          <div className="question-tools">
            {data.policies.clear_answer_allowed && (
              <Button
                variant="secondary"
                disabled={!question.selected_option_ids.length}
                onClick={() =>
                  void save(
                    [],
                    question.is_marked_for_review,
                    question.save_version,
                  )
                }
              >
                <X size={15} />
                Clear answer
              </Button>
            )}
            {data.policies.review_marking_allowed && (
              <Button
                variant="secondary"
                onClick={() =>
                  void save(
                    question.selected_option_ids,
                    !question.is_marked_for_review,
                    question.save_version,
                  )
                }
              >
                <Flag size={15} />
                {question.is_marked_for_review
                  ? "Remove review mark"
                  : "Mark for review"}
              </Button>
            )}
            <Button
              variant="secondary"
              onClick={() => {
                void document.documentElement.requestFullscreen?.();
                void report("full_screen_entered");
              }}
            >
              <Expand size={15} />
              Full screen
            </Button>
          </div>
          <footer className="attempt-navigation">
            <Button
              variant="secondary"
              disabled={!previous || !data.policies.previous_navigation_allowed}
              onClick={() =>
                previous && void navigateQuestion(previous.public_id)
              }
            >
              <ArrowLeft />
              Previous
            </Button>
            <div>
              <Button
                variant="secondary"
                disabled={!next}
                onClick={() => next && void navigateQuestion(next.public_id)}
              >
                Next
                <ArrowRight />
              </Button>
              <Button
                disabled={!next}
                onClick={() => next && void navigateQuestion(next.public_id)}
              >
                Save & next
                <ArrowRight />
              </Button>
            </div>
          </footer>
        </section>
        <aside
          className={paletteOpen ? "attempt-palette open" : "attempt-palette"}
        >
          <header>
            <div>
              <strong>Question palette</strong>
              <small>
                {data.summary.answered} of {data.summary.total} answered
              </small>
            </div>
            <button onClick={() => setPaletteOpen(false)}>
              <X />
            </button>
          </header>
          <div className="palette-grid">
            {data.palette.map((item) => (
              <button
                key={item.public_id}
                className={`${item.current ? "current " : ""}${item.answered && item.marked_for_review ? "answered-review" : item.marked_for_review ? "review" : item.answered ? "answered" : item.visited ? "visited" : ""}`}
                onClick={() => void navigateQuestion(item.public_id)}
              >
                {item.sequence_number}
              </button>
            ))}
          </div>
          <div className="palette-legend">
            <span>
              <i className="answered" />
              Answered
            </span>
            <span>
              <i className="review" />
              Review
            </span>
            <span>
              <i className="visited" />
              Unanswered
            </span>
          </div>
          <dl className="attempt-summary">
            <div>
              <dt>Answered</dt>
              <dd>{data.summary.answered}</dd>
            </div>
            <div>
              <dt>Unanswered</dt>
              <dd>{data.summary.unanswered}</dd>
            </div>
            <div>
              <dt>Not visited</dt>
              <dd>{data.summary.not_visited}</dd>
            </div>
            <div>
              <dt>For review</dt>
              <dd>{data.summary.marked_for_review}</dd>
            </div>
          </dl>
        </aside>
      </div>
      <button className="palette-trigger" onClick={() => setPaletteOpen(true)}>
        <Menu />
        Question palette
      </button>
      <Modal
        open={submitOpen}
        title="Submit examination?"
        onClose={() => setSubmitOpen(false)}
      >
        <div className="submit-summary">
          <AlertTriangle />
          <p>
            Submission locks this attempt immediately. You cannot change answers
            afterward.
          </p>
          <dl>
            <div>
              <dt>Answered</dt>
              <dd>{data.summary.answered}</dd>
            </div>
            <div>
              <dt>Unanswered</dt>
              <dd>{data.summary.unanswered}</dd>
            </div>
            <div>
              <dt>Marked for review</dt>
              <dd>{data.summary.marked_for_review}</dd>
            </div>
          </dl>
          <div className="modal-actions">
            <Button variant="secondary" onClick={() => setSubmitOpen(false)}>
              Continue exam
            </Button>
            <Button
              variant="danger"
              disabled={submit.isPending}
              onClick={() => submit.mutate()}
            >
              Confirm submission
            </Button>
          </div>
        </div>
      </Modal>
    </main>
  );
}
