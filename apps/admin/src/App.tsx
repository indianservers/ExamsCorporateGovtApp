import {
  Activity,
  BarChart3,
  BookOpenCheck,
  ClipboardList,
  FileText,
  Gauge,
  RadioTower,
  ScrollText,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  UserCog,
  Users,
  UsersRound,
} from "lucide-react";
import { Routes, Route } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ADMIN_ROLES } from "@exam/shared-config";
import {
  AppShell,
  Badge,
  Card,
  LoginPage,
  NotFoundPage,
  PageHeader,
  ProtectedRoute,
  RequiredPasswordChangePage,
  Table,
  UnauthorizedPage,
  useAuth,
} from "@exam/shared-ui";
import { AdminsPage, AuditPage, GroupsPage, StudentsPage } from "./Management";
import {
  QuestionBankPage,
  QuestionEditorPage,
  ReviewQueuePage,
} from "./QuestionBank";
import { LiveMonitoringPage } from "./Monitoring";
import {
  CandidateResultDetailPage,
  ResultDashboardPage,
  ResultExamsPage,
} from "./Results";
import { ReportsPage } from "./Reports";

const baseNav = [
  { label: "Dashboard", to: "/", icon: Gauge },
  { label: "Students", to: "/students", icon: Users },
  { label: "Student Groups", to: "/groups", icon: UsersRound },
  { label: "Question Bank", to: "/questions", icon: BookOpenCheck },
  { label: "Exams", to: "/exams", icon: ClipboardList },
  { label: "Live Monitoring", to: "/monitoring", icon: RadioTower },
  { label: "Results", to: "/results", icon: BarChart3 },
  { label: "Reports", to: "/reports", icon: FileText },
  { label: "Audit Log", to: "/audit-logs", icon: ScrollText },
  { label: "Settings", to: "/settings", icon: Settings },
];
const placeholders: Record<
  string,
  { title: string; description: string; icon: typeof Users }
> = {
  exams: {
    title: "Exams",
    description:
      "Full examination authoring belongs to Phase 4 and is not present in this repository baseline.",
    icon: ClipboardList,
  },
  settings: {
    title: "Settings",
    description:
      "Organisation and platform controls will be added incrementally.",
    icon: Settings,
  },
};
function Dashboard() {
  const { api } = useAuth();
  const dashboard = useQuery({queryKey:["admin-dashboard"],queryFn:async()=>(await api.get("/admin/dashboard")).data.data,refetchInterval:30000});
  const live=dashboard.data||{};
  return (
    <>
      <PageHeader
        eyebrow="Operations overview"
        title="Examination dashboard"
        description="Secure delivery, evaluation, publication, ranking, exports and live monitoring are online."
      />
      <div className="stats-grid">
        <Card>
          <span className="stat-icon blue">
            <Users />
          </span>
          <div>
            <small>Active exams</small>
            <strong>{live.active_exams??0}</strong>
            <em>{live.upcoming_exams??0} upcoming</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon violet">
            <BookOpenCheck />
          </span>
          <div>
            <small>Pending reviews</small>
            <strong>{live.pending_question_reviews??0}</strong>
            <em>Question approval queue</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon green">
            <Activity />
          </span>
          <div>
            <small>Attempts in progress</small>
            <strong>{live.in_progress_attempts??0}</strong>
            <em>{live.students_online??0} students online</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon amber">
            <SlidersHorizontal />
          </span>
          <div>
            <small>Operational follow-up</small>
            <strong>{live.pending_result_publications??0}</strong>
            <em>{live.recent_incidents??0} recent incidents</em>
          </div>
        </Card>
      </div>
      <div className="dashboard-grid">
        <Card>
          <div className="card-heading">
            <div>
              <h2>Platform readiness</h2>
              <p>Core capabilities delivered to date</p>
            </div>
            <Badge tone="success">Operational</Badge>
          </div>
          <Table
            headers={["Capability", "Status", "Scope"]}
            rows={[
              [
                "Identity & access",
                <Badge tone="success">Ready</Badge>,
                "Rotation + revocation",
              ],
              [
                "Question Bank",
                <Badge tone="success">Ready</Badge>,
                "Workflow + versions",
              ],
              [
                "Attempt delivery",
                <Badge tone="success">Ready</Badge>,
                "Allocation + autosave",
              ],
              [
                "Evaluation & results",
                <Badge tone="success">Ready</Badge>,
                "Scoring + publication",
              ],
            ]}
          />
        </Card>
        <Card>
          <div className="card-heading">
            <div>
              <h2>Result controls</h2>
              <p>Phase 6 protections</p>
            </div>
          </div>
          <ol className="timeline">
            <li>
              <span>1</span>
              <div>
                <strong>Immutable scoring</strong>
                <small>
                  Every outcome records snapshots, formula and checksum
                </small>
              </div>
            </li>
            <li>
              <span>2</span>
              <div>
                <strong>Controlled publication</strong>
                <small>
                  Withholding and visibility rules are enforced server-side
                </small>
              </div>
            </li>
            <li>
              <span>3</span>
              <div>
                <strong>Auditable corrections</strong>
                <small>Re-evaluation creates a new preserved version</small>
              </div>
            </li>
          </ol>
        </Card>
      </div>
    </>
  );
}
function Placeholder({ type }: { type: string }) {
  const item = placeholders[type];
  const Icon = item.icon;
  return (
    <>
      <PageHeader title={item.title} description={item.description} />
      <Card className="empty-card">
        <span>
          <Icon size={30} />
        </span>
        <h2>{item.title} foundation ready</h2>
        <p>
          The underlying access controls, data model and application route are
          prepared for implementation.
        </p>
        <Badge>Coming in a later phase</Badge>
      </Card>
    </>
  );
}
export default function App() {
  const { user } = useAuth();
  let nav = user?.roles.some((r) => r.code === "super_admin")
    ? [
        ...baseNav.slice(0, 3),
        { label: "Administrators", to: "/administrators", icon: UserCog },
        ...baseNav.slice(3),
      ]
    : baseNav;
  if (
    !user?.roles.some((r) =>
      ["super_admin", "exam_admin", "invigilator"].includes(r.code),
    )
  )
    nav = nav.filter((x) => x.to !== "/monitoring");
  if (
    !user?.roles.some((r) =>
      ["super_admin", "exam_admin", "report_viewer"].includes(r.code),
    )
  )
    nav = nav.filter((x) => x.to !== "/results" && x.to !== "/reports");
  if (
    user?.roles.some((r) =>
      ["super_admin", "question_reviewer"].includes(r.code),
    )
  )
    nav = [
      ...nav.slice(
        0,
        nav.findIndex((x) => x.to === "/exams"),
      ),
      { label: "Review Queue", to: "/review-queue", icon: ShieldCheck },
      ...nav.slice(nav.findIndex((x) => x.to === "/exams")),
    ];
  return (
    <Routes>
      <Route path="/login" element={<LoginPage portal="admin" />} />
      <Route path="/unauthorized" element={<UnauthorizedPage />} />
      <Route
        path="/change-password"
        element={
          <ProtectedRoute allowedRoles={ADMIN_ROLES}>
            <RequiredPasswordChangePage />
          </ProtectedRoute>
        }
      />
      <Route
        element={
          <ProtectedRoute allowedRoles={ADMIN_ROLES}>
            <AppShell portal="admin" nav={nav} />
          </ProtectedRoute>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="students" element={<StudentsPage />} />
        <Route path="groups" element={<GroupsPage />} />
        <Route path="administrators" element={<AdminsPage />} />
        <Route path="questions" element={<QuestionBankPage />} />
        <Route path="questions/new" element={<QuestionEditorPage />} />
        <Route
          path="questions/:publicId/edit"
          element={<QuestionEditorPage />}
        />
        <Route path="review-queue" element={<ReviewQueuePage />} />
        <Route path="monitoring" element={<LiveMonitoringPage />} />
        <Route path="results" element={<ResultExamsPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="results/:versionId" element={<ResultDashboardPage />} />
        <Route
          path="results/attempts/:attemptId"
          element={<CandidateResultDetailPage />}
        />
        <Route path="audit-logs" element={<AuditPage />} />
        {Object.keys(placeholders).map((key) => (
          <Route key={key} path={key} element={<Placeholder type={key} />} />
        ))}
      </Route>
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
