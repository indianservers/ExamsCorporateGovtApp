import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Award,
  BarChart3,
  CheckCircle2,
  Download,
  Eye,
  FileSpreadsheet,
  Gauge,
  RefreshCw,
  Send,
  ShieldAlert,
  Users,
} from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Badge,
  Button,
  Card,
  PageHeader,
  useAuth,
  useToast,
} from "@exam/shared-ui";
type Envelope<T> = { data: T };
const duration = (seconds: number | null) =>
  seconds == null ? "—" : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;

export function ResultExamsPage() {
  const { api } = useAuth();
  const nav = useNavigate();
  const q = useQuery({
    queryKey: ["result-exams"],
    queryFn: async () =>
      (await api.get<Envelope<{ items: any[] }>>("/admin/results/exams")).data
        .data.items,
  });
  return (
    <>
      <PageHeader
        eyebrow="Evaluation control"
        title="Examination results"
        description="Official scores are generated from immutable server-side answer and marking snapshots."
      />
      <div className="exam-card-grid">
        {q.data?.map((item) => (
          <Card key={item.exam_version_public_id} className="result-exam-card">
            <div className="exam-card-top">
              <Badge
                tone={
                  item.publication.status === "published"
                    ? "success"
                    : "warning"
                }
              >
                {item.publication.status}
              </Badge>
              <code>
                {item.code} · v{item.version}
              </code>
            </div>
            <h2>{item.title}</h2>
            <div className="result-kpis">
              <span>
                <strong>{item.participation.submitted}</strong>
                <small>Submitted</small>
              </span>
              <span>
                <strong>{item.performance.average_marks}</strong>
                <small>Average</small>
              </span>
              <span>
                <strong>{item.performance.pass_percentage}%</strong>
                <small>Pass rate</small>
              </span>
            </div>
            <Button
              onClick={() => nav(`/results/${item.exam_version_public_id}`)}
            >
              <BarChart3 size={16} />
              Open result dashboard
            </Button>
          </Card>
        ))}
        {!q.data?.length && (
          <Card className="empty-card">
            <Award />
            <h2>No result-ready exams</h2>
            <p>Submitted attempts will appear here after evaluation.</p>
          </Card>
        )}
      </div>
    </>
  );
}

export function ResultDashboardPage() {
  const { versionId } = useParams();
  const { api } = useAuth();
  const { notify } = useToast();
  const nav = useNavigate();
  const qc = useQueryClient();
  const dash = useQuery({
    queryKey: ["result-dashboard", versionId],
    queryFn: async () =>
      (await api.get<Envelope<any>>(`/admin/results/exams/${versionId}`)).data
        .data,
  });
  const candidates = useQuery({
    queryKey: ["result-candidates", versionId],
    queryFn: async () =>
      (
        await api.get<Envelope<{ items: any[] }>>(
          `/admin/results/exams/${versionId}/candidates`,
        )
      ).data.data.items,
  });
  const publish = useMutation({
    mutationFn: () =>
      api.post(`/admin/results/exams/${versionId}/publish`, {
        publication_mode: "manual",
        remarks: "Published after evaluation review",
      }),
    onSuccess: () => {
      notify("Results published to eligible students", "success");
      void qc.invalidateQueries({ queryKey: ["result-dashboard", versionId] });
    },
    onError: (e: any) =>
      notify(
        e.response?.data?.message || "Publication could not be completed",
        "error",
      ),
  });
  const data = dash.data;
  const download = async (format: "csv" | "xlsx") => {
    const response = await api.get(
      `/admin/results/exams/${versionId}/export?format=${format}&export_type=summary_results`,
      { responseType: "blob" },
    );
    const url = URL.createObjectURL(response.data);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `results.${format}`;
    anchor.click();
    URL.revokeObjectURL(url);
  };
  if (!data) return <Card>Loading result dashboard…</Card>;
  return (
    <>
      <PageHeader
        eyebrow={`${data.exam.code} · Version ${data.exam.version}`}
        title={data.exam.title}
        description={`Pass threshold ${data.rules.pass_percentage}% · ${data.rules.multiple_correct_mode.replaceAll("_", " ")} scoring`}
        action={
          <div className="page-actions">
            <Button variant="secondary" onClick={() => nav("/results")}>
              <ArrowLeft size={16} />
              All exams
            </Button>
            <Button
              disabled={publish.isPending}
              onClick={() => publish.mutate()}
            >
              <Send size={16} />
              Publish results
            </Button>
          </div>
        }
      />
      <div className="stats-grid">
        <Card>
          <span className="stat-icon blue">
            <Users />
          </span>
          <div>
            <small>Participation</small>
            <strong>
              {data.participation.submitted}/{data.participation.assigned}
            </strong>
            <em>{data.participation.absent} absent</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon green">
            <CheckCircle2 />
          </span>
          <div>
            <small>Pass percentage</small>
            <strong>{data.performance.pass_percentage}%</strong>
            <em>{data.participation.passed} passed</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon violet">
            <Gauge />
          </span>
          <div>
            <small>Average score</small>
            <strong>{data.performance.average_marks}</strong>
            <em>Median {data.performance.median_marks}</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon amber">
            <Award />
          </span>
          <div>
            <small>Score range</small>
            <strong>
              {data.performance.lowest_marks}–{data.performance.highest_marks}
            </strong>
            <em>{data.publication.status}</em>
          </div>
        </Card>
      </div>
      <div className="results-grid">
        <Card>
          <div className="card-heading">
            <div>
              <h2>Score distribution</h2>
              <p>Candidate percentage bands</p>
            </div>
          </div>
          <div className="distribution-chart">
            {data.performance.score_distribution.map((band: any) => (
              <div key={band.label}>
                <span style={{ height: `${Math.max(6, band.count * 22)}px` }} />
                <strong>{band.count}</strong>
                <small>{band.label}</small>
              </div>
            ))}
          </div>
        </Card>
        <Card>
          <div className="card-heading">
            <div>
              <h2>Attempt breakdown</h2>
              <p>Finalized participation</p>
            </div>
            <Badge
              tone={
                data.publication.status === "published" ? "success" : "warning"
              }
            >
              {data.publication.status}
            </Badge>
          </div>
          <dl className="result-breakdown">
            <div>
              <dt>Started</dt>
              <dd>{data.participation.started}</dd>
            </div>
            <div>
              <dt>Auto-submitted</dt>
              <dd>{data.participation.auto_submitted}</dd>
            </div>
            <div>
              <dt>Failed</dt>
              <dd>{data.participation.failed}</dd>
            </div>
            <div>
              <dt>Average completion</dt>
              <dd>{duration(data.performance.average_completion_seconds)}</dd>
            </div>
          </dl>
        </Card>
      </div>
      <Card>
        <div className="card-heading">
          <div>
            <h2>Section performance</h2>
            <p>Average official performance across evaluated candidates</p>
          </div>
        </div>
        <div className="section-score-grid">
          {data.performance.section_performance.map((item: any) => (
            <div key={item.section}>
              <strong>{item.section}</strong>
              <span>{item.average_marks} average marks</span>
              <small>{item.average_percentage}% average performance</small>
            </div>
          ))}
        </div>
      </Card>
      <Card>
        <div className="card-heading">
          <div>
            <h2>Candidate results</h2>
            <p>Latest immutable evaluation for each attempt</p>
          </div>
          <div className="page-actions">
            <Button variant="secondary" onClick={() => void download("csv")}>
              <Download size={15} />
              CSV
            </Button>
            <Button variant="secondary" onClick={() => void download("xlsx")}>
              <FileSpreadsheet size={15} />
              XLSX
            </Button>
            <Button
              variant="secondary"
              onClick={() => void candidates.refetch()}
            >
              <RefreshCw size={15} />
            </Button>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Candidate</th>
                <th>Attempt</th>
                <th>Status</th>
                <th>Submitted</th>
                <th>Completion</th>
                <th>Score</th>
                <th>Percentage</th>
                <th>Outcome</th>
                <th>Rank</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {candidates.data?.map((item) => (
                <tr key={item.attempt_public_id}>
                  <td>
                    <strong>{item.student}</strong>
                    <small className="cell-sub">{item.student_code}</small>
                  </td>
                  <td>#{item.attempt_number}</td>
                  <td>
                    <Badge>{item.result_status.replaceAll("_", " ")}</Badge>
                  </td>
                  <td>
                    {item.submitted_at
                      ? new Date(item.submitted_at).toLocaleString()
                      : "—"}
                  </td>
                  <td>{duration(item.completion_seconds)}</td>
                  <td>
                    {item.score ?? "—"} / {item.total_marks ?? "—"}
                  </td>
                  <td>
                    {item.percentage == null ? "—" : `${item.percentage}%`}
                  </td>
                  <td>
                    <Badge
                      tone={
                        item.pass_status === "passed" ? "success" : "warning"
                      }
                    >
                      {item.pass_status || "pending"}
                    </Badge>
                  </td>
                  <td>{item.rank ?? "—"}</td>
                  <td>
                    <Button
                      variant="secondary"
                      onClick={() =>
                        nav(`/results/attempts/${item.attempt_public_id}`)
                      }
                    >
                      <Eye size={14} />
                      View
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}

export function CandidateResultDetailPage() {
  const { attemptId } = useParams();
  const { api } = useAuth();
  const { notify } = useToast();
  const nav = useNavigate();
  const q = useQuery({
    queryKey: ["candidate-result", attemptId],
    queryFn: async () =>
      (await api.get<Envelope<any>>(`/admin/results/attempts/${attemptId}`))
        .data.data,
  });
  const data = q.data;
  const reEvaluate = async () => {
    const reason = window.prompt("Approved re-evaluation reason:");
    if (!reason || reason.length < 10) return;
    try {
      await api.post(`/admin/results/attempts/${attemptId}/re-evaluate`, {
        request_id: crypto.randomUUID(),
        reason,
        approved: true,
      });
      notify("New evaluation version created", "success");
      void q.refetch();
    } catch (e: any) {
      notify(e.response?.data?.message || "Re-evaluation failed", "error");
    }
  };
  if (!data) return <Card>Loading candidate evaluation…</Card>;
  return (
    <>
      <PageHeader
        eyebrow={`${data.exam.code} · Attempt ${data.attempt.number}`}
        title={data.candidate.name}
        description={`${data.candidate.student_code} · Evaluation version ${data.evaluation_version}`}
        action={
          <div className="page-actions">
            <Button variant="secondary" onClick={() => nav(-1)}>
              <ArrowLeft size={16} />
              Back
            </Button>
            <Button variant="secondary" onClick={() => void reEvaluate()}>
              <RefreshCw size={16} />
              Re-evaluate
            </Button>
          </div>
        }
      />
      <div className="stats-grid">
        <Card>
          <span className="stat-icon green">
            <Award />
          </span>
          <div>
            <small>Official score</small>
            <strong>
              {data.score.marks_obtained}/{data.score.total_marks}
            </strong>
            <em>{data.score.percentage}%</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon blue">
            <CheckCircle2 />
          </span>
          <div>
            <small>Outcome</small>
            <strong>{data.score.pass_status}</strong>
            <em>Rank {data.score.rank ?? "pending"}</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon amber">
            <ShieldAlert />
          </span>
          <div>
            <small>Responses</small>
            <strong>{data.score.correct} correct</strong>
            <em>
              {data.score.incorrect} incorrect · {data.score.unanswered}{" "}
              unanswered
            </em>
          </div>
        </Card>
      </div>
      <Card>
        <div className="card-heading">
          <div>
            <h2>Section performance</h2>
            <p>Stored question-score rollup</p>
          </div>
        </div>
        <div className="section-score-grid">
          {data.sections.map((section: any) => (
            <div key={section.section}>
              <strong>{section.section}</strong>
              <span>
                {section.marks_obtained}/{section.maximum_marks}
              </span>
              <small>
                {section.percentage}% · {section.correct} correct
              </small>
            </div>
          ))}
        </div>
      </Card>
      <Card>
        <div className="card-heading">
          <div>
            <h2>Subject, topic and difficulty analysis</h2>
            <p>Accuracy and attempt-rate rollups from immutable question versions</p>
          </div>
        </div>
        <div className="section-score-grid">
          {data.analysis.map((item: any) => (
            <div key={`${item.dimension}-${item.label}`}>
              <small>{item.dimension}</small>
              <strong>{item.label}</strong>
              <span>
                {item.marks_obtained}/{item.maximum_marks}
              </span>
              <small>
                {item.accuracy_rate}% accuracy · {item.attempt_rate}% attempted
              </small>
            </div>
          ))}
        </div>
      </Card>
      <Card>
        <div className="card-heading">
          <div>
            <h2>Question-level evaluation</h2>
            <p>Authorized answer-key and scoring audit</p>
          </div>
        </div>
        <div className="score-review-list">
          {data.questions.map((item: any, index: number) => (
            <article key={index}>
              <div>
                <Badge
                  tone={
                    item.answer_status === "correct"
                      ? "success"
                      : item.answer_status === "unanswered"
                        ? "neutral"
                        : "warning"
                  }
                >
                  {item.answer_status.replaceAll("_", " ")}
                </Badge>
                <strong>Question {index + 1}</strong>
                <span>
                  {item.marks_awarded}/{item.maximum_marks} marks
                </span>
              </div>
              <p>{item.question}</p>
              <small>{item.scoring_reason}</small>
              <code>
                Response: {item.response.join(", ") || "None"} · Key:{" "}
                {item.correct_answer.join(", ")}
              </code>
            </article>
          ))}
        </div>
      </Card>
      <Card>
        <div className="card-heading">
          <div>
            <h2>Attempt integrity timeline</h2>
            <p>Device, network and monitoring evidence</p>
          </div>
        </div>
        <dl className="result-breakdown">
          <div>
            <dt>Device ID</dt>
            <dd>{data.device.device_id || "Not bound"}</dd>
          </div>
          <div>
            <dt>IP addresses</dt>
            <dd>
              {data.device.initial_ip || "—"} / {data.device.latest_ip || "—"}
            </dd>
          </div>
          <div>
            <dt>Warning events</dt>
            <dd>
              {
                data.timeline.filter((item: any) =>
                  [
                    "full_screen_exited",
                    "tab_hidden",
                    "network_disconnected",
                    "invalid_answer_request",
                  ].includes(item.type),
                ).length
              }
            </dd>
          </div>
          <div>
            <dt>Recorded events</dt>
            <dd>{data.timeline.length}</dd>
          </div>
        </dl>
        <div className="history-list">
          {data.timeline.slice(-8).map((item: any, index: number) => (
            <div key={`${item.type}-${index}`}>
              <strong>{item.type.replaceAll("_", " ")}</strong>
              <span>{new Date(item.time).toLocaleString()}</span>
              <small>{JSON.stringify(item.metadata || {})}</small>
            </div>
          ))}
        </div>
      </Card>
      <Card>
        <div className="card-heading">
          <div>
            <h2>Evaluation history</h2>
            <p>Earlier versions are preserved</p>
          </div>
        </div>
        <div className="history-list">
          {data.evaluation_history.map((item: any) => (
            <div key={item.version}>
              <strong>Version {item.version}</strong>
              <span>
                {item.score} marks · {item.status.replaceAll("_", " ")}
              </span>
              <small>
                {item.reason || "Initial evaluation"} ·{" "}
                {item.checksum.slice(0, 16)}…
              </small>
            </div>
          ))}
        </div>
      </Card>
    </>
  );
}
