import {
  Award,
  CalendarClock,
  CheckCircle2,
  CircleHelp,
  Clock3,
  FileCheck2,
  Gauge,
  History,
  IdCard,
  ListChecks,
  UserRound,
} from "lucide-react";
import { Routes, Route } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { STUDENT_ROLES } from "@exam/shared-config";
import {
  AppShell,
  Badge,
  Card,
  LoginPage,
  NotFoundPage,
  PageHeader,
  ProtectedRoute,
  RequiredPasswordChangePage,
  ResetPasswordPage,
  UnauthorizedPage,
  useAuth,
} from "@exam/shared-ui";
import { ProfilePage } from "./ProfilePage";
import { AttemptPage, ExamsPage, PreExamPage } from "./ExamAttempt";
import { StudentResultDetailPage, StudentResultsPage } from "./Results";
const nav = [
  { label: "Dashboard", to: "/", icon: Gauge },
  { label: "Assigned Exams", to: "/exams", icon: ListChecks },
  { label: "Exam History", to: "/history", icon: History },
  { label: "Results", to: "/results", icon: Award },
  { label: "Profile", to: "/profile", icon: UserRound },
  { label: "Help", to: "/help", icon: CircleHelp },
];
const pages: Record<
  string,
  { title: string; description: string; icon: typeof Award }
> = {
  history: {
    title: "Exam History",
    description:
      "Completed and expired examination attempts will be listed here.",
    icon: History,
  },
  help: {
    title: "Help & Support",
    description: "Find examination guidance and contact your coordinator.",
    icon: CircleHelp,
  },
};
function Dashboard() {
  const { api } = useAuth();
  const q=useQuery({queryKey:["student-dashboard"],queryFn:async()=>(await api.get("/student/dashboard")).data.data,refetchInterval:30000});const data=q.data||{};
  return (
    <>
      <PageHeader
        eyebrow="Candidate workspace"
        title="Welcome to ExamSphere"
        description="Your secure examination workspace is ready. Assigned assessments will appear here when scheduled."
      />
      <Card className="welcome-banner">
        <div>
          <Badge tone="success">Profile active</Badge>
          <h2>You’re all set for your next assessment.</h2>
          <p>
            Before an exam begins, verify your profile, device and internet
            connection. Instructions will be shown before every attempt.
          </p>
        </div>
        <span>
          <FileCheck2 size={46} />
        </span>
      </Card>
      <div className="stats-grid">
        <Card>
          <span className="stat-icon green">
            <CalendarClock />
          </span>
          <div>
            <small>Upcoming exams</small>
            <strong>{data.upcoming_exams??0}</strong>
            <em>{data.next_exam_at?new Date(data.next_exam_at).toLocaleString():"No exams scheduled"}</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon violet">
            <Clock3 />
          </span>
          <div>
            <small>Active exams</small>
            <strong>{data.active_attempt_public_id?1:0}</strong>
            <em>{data.active_attempt_public_id?"Resume from Assigned Exams":"No active attempts"}</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon blue">
            <CheckCircle2 />
          </span>
          <div>
            <small>Completed exams</small>
            <strong>{data.completed_attempts??0}</strong>
            <em>Server-confirmed submissions</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon amber">
            <Award />
          </span>
          <div>
            <small>Published results</small>
            <strong>{data.published_results??0}</strong>
            <em>Released by exam authority</em>
          </div>
        </Card>
      </div>
      <div className="dashboard-grid">
        <Card>
          <div className="card-heading">
            <div>
              <h2>Getting exam-ready</h2>
              <p>A quick preparation checklist</p>
            </div>
          </div>
          <ul className="checklist">
            <li>
              <CheckCircle2 />
              <div>
                <strong>Confirm your identity</strong>
                <small>
                  Your registered details must match your identification.
                </small>
              </div>
            </li>
            <li>
              <CheckCircle2 />
              <div>
                <strong>Use a reliable device</strong>
                <small>Choose a supported browser and stable connection.</small>
              </div>
            </li>
            <li>
              <CheckCircle2 />
              <div>
                <strong>Read instructions carefully</strong>
                <small>Every assessment may have different rules.</small>
              </div>
            </li>
          </ul>
        </Card>
        <Card>
          <div className="card-heading">
            <div>
              <h2>Candidate profile</h2>
              <p>Secure account summary</p>
            </div>
            <IdCard size={22} />
          </div>
          <dl className="profile-list">
            <div>
              <dt>Candidate code</dt>
              <dd>STU-001</dd>
            </div>
            <div>
              <dt>Account status</dt>
              <dd>
                <Badge tone="success">Active</Badge>
              </dd>
            </div>
            <div>
              <dt>Portal access</dt>
              <dd>Student</dd>
            </div>
          </dl>
        </Card>
      </div>
    </>
  );
}
function Placeholder({ type }: { type: string }) {
  const item = pages[type];
  const Icon = item.icon;
  return (
    <>
      <PageHeader title={item.title} description={item.description} />
      <Card className="empty-card">
        <span>
          <Icon size={30} />
        </span>
        <h2>No information to show yet</h2>
        <p>
          This area is connected and ready for the corresponding examination
          workflow in a future phase.
        </p>
        <Badge>Future phase placeholder</Badge>
      </Card>
    </>
  );
}
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage portal="student" />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/unauthorized" element={<UnauthorizedPage />} />
      <Route
        path="/change-password"
        element={
          <ProtectedRoute allowedRoles={STUDENT_ROLES}>
            <RequiredPasswordChangePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/attempts/:attemptId"
        element={
          <ProtectedRoute allowedRoles={STUDENT_ROLES}>
            <AttemptPage />
          </ProtectedRoute>
        }
      />
      <Route
        element={
          <ProtectedRoute allowedRoles={STUDENT_ROLES}>
            <AppShell portal="student" nav={nav} />
          </ProtectedRoute>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="exams" element={<ExamsPage />} />
        <Route path="exams/:assignmentId" element={<PreExamPage />} />
        <Route path="results" element={<StudentResultsPage />} />
        <Route
          path="results/:evaluationId"
          element={<StudentResultDetailPage />}
        />
        <Route path="profile" element={<ProfilePage />} />
        {Object.keys(pages).map((key) => (
          <Route key={key} path={key} element={<Placeholder type={key} />} />
        ))}
      </Route>
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
