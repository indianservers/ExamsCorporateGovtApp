import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  MonitorDot,
  RefreshCw,
  ShieldAlert,
  Wifi,
  WifiOff,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  PageHeader,
  useAuth,
  useToast,
} from "@exam/shared-ui";
type Envelope<T> = { data: T };
type Live = {
  attempt_public_id: string;
  student: { name: string };
  exam: { title: string };
  status: string;
  remaining_seconds: number;
  near_expiry: boolean;
  last_activity_at: string;
  connection_status: string;
  answered_count: number;
  total_questions: number;
  current_section: string;
  warning_event_count: number;
  open_incident_count: number;
  latest_ip_address: string;
};
type LiveData = {
  summary: {
    not_started: number;
    in_progress: number;
    submitted: number;
    disconnected: number;
    near_expiry: number;
    warnings: number;
  };
  items: Live[];
};
const clock = (seconds: number) =>
  `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
export function LiveMonitoringPage() {
  const { api } = useAuth();
  const { notify } = useToast();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["live-attempts"],
    queryFn: async () =>
      (await api.get<Envelope<LiveData>>("/admin/live-attempts")).data.data,
    refetchInterval: 10000,
  });
  const override = async (item: Live) => {
    const reason = window.prompt(
      `Reason for clearing ${item.student.name}'s device binding:`,
    );
    if (!reason || reason.length < 10) return;
    try {
      await api.post(
        `/admin/attempts/${item.attempt_public_id}/device-override`,
        { reason },
      );
      notify("Device binding cleared; the student may resume", "success");
      void qc.invalidateQueries({ queryKey: ["live-attempts"] });
    } catch (e: any) {
      notify(e.response?.data?.message || "Override was rejected", "error");
    }
  };
  const incident = async (item: Live) => {
    const description = window.prompt(
      `Describe the incident for ${item.student.name}:`,
    );
    if (!description || description.length < 10) return;
    await api.post(`/admin/attempts/${item.attempt_public_id}/incidents`, {
      incident_type: "technical_issue",
      severity: "medium",
      description,
      evidence_metadata: { source: "live_monitoring" },
    });
    notify("Incident recorded for review", "success");
    void q.refetch();
  };
  const note = async (item: Live) => {
    const value = window.prompt("Invigilator note:");
    if (!value) return;
    await api.post(`/admin/attempts/${item.attempt_public_id}/notes`, {
      note: value,
    });
    notify("Monitoring note added", "success");
  };
  const flag = async (item: Live) => {
    const value = window.prompt("Reason for requesting Admin review:");
    if (!value) return;
    await api.post(`/admin/attempts/${item.attempt_public_id}/flag`, {
      note: value,
    });
    notify("Attempt flagged for Admin review", "success");
  };
  const announce = async (item: Live) => {
    const message = window.prompt("Permitted announcement to this candidate:");
    if (!message) return;
    await api.post(
      `/admin/attempts/${item.attempt_public_id}/announcement`,
      { message },
    );
    notify("Announcement sent to the candidate", "success");
  };
  return (
    <>
      <PageHeader
        eyebrow="Attempt operations"
        title="Live monitoring"
        description="Server-derived activity, progress, incidents and connectivity signals. Warnings are indicators, not proof of misconduct."
        action={
          <Button variant="secondary" onClick={() => void q.refetch()}>
            <RefreshCw size={16} />
            Refresh
          </Button>
        }
      />
      <div className="stats-grid">
        <Card>
          <span className="stat-icon green">
            <MonitorDot />
          </span>
          <div>
            <small>In progress</small>
            <strong>{q.data?.summary.in_progress || 0}</strong>
            <em>{q.data?.summary.not_started || 0} not started</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon blue">
            <MonitorDot />
          </span>
          <div>
            <small>Submitted</small>
            <strong>{q.data?.summary.submitted || 0}</strong>
            <em>Finalized attempts</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon amber">
            <ShieldAlert />
          </span>
          <div>
            <small>Warnings</small>
            <strong>{q.data?.summary.warnings || 0}</strong>
            <em>{q.data?.summary.near_expiry || 0} near expiry</em>
          </div>
        </Card>
        <Card>
          <span className="stat-icon violet">
            <WifiOff />
          </span>
          <div>
            <small>Disconnected</small>
            <strong>{q.data?.summary.disconnected || 0}</strong>
            <em>Activity stale over 60 seconds</em>
          </div>
        </Card>
      </div>
      <Card>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Student</th>
                <th>Exam / section</th>
                <th>Status</th>
                <th>Remaining</th>
                <th>Progress</th>
                <th>Connection</th>
                <th>Last activity</th>
                <th>Warnings</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {q.data?.items.map((item) => (
                <tr key={item.attempt_public_id}>
                  <td>
                    <strong>{item.student.name}</strong>
                    <small className="cell-sub">{item.latest_ip_address}</small>
                  </td>
                  <td>
                    {item.exam.title}
                    <small className="cell-sub">{item.current_section}</small>
                  </td>
                  <td>
                    <Badge tone="success">
                      {item.status.replaceAll("_", " ")}
                    </Badge>
                  </td>
                  <td>
                    <strong
                      className={
                        item.near_expiry
                          ? "monitor-time warning"
                          : "monitor-time"
                      }
                    >
                      {clock(item.remaining_seconds)}
                    </strong>
                  </td>
                  <td>
                    {item.answered_count} / {item.total_questions}
                  </td>
                  <td>
                    <span
                      className={`connection-chip ${item.connection_status}`}
                    >
                      {item.connection_status === "online" ? (
                        <Wifi size={14} />
                      ) : (
                        <WifiOff size={14} />
                      )}{" "}
                      {item.connection_status}
                    </span>
                  </td>
                  <td>
                    {item.last_activity_at
                      ? new Date(item.last_activity_at).toLocaleTimeString()
                      : "—"}
                  </td>
                  <td>
                    {item.warning_event_count ? (
                      <Badge tone="warning">
                        <AlertTriangle size={12} />
                        {item.warning_event_count}
                      </Badge>
                    ) : (
                      "0"
                    )}
                    {item.open_incident_count ? (
                      <small className="cell-sub">
                        {item.open_incident_count} incident(s)
                      </small>
                    ) : null}
                  </td>
                  <td>
                    <div className="monitor-actions">
                      <Button
                        variant="secondary"
                        onClick={() => void note(item)}
                      >
                        Note
                      </Button>
                    <Button
                      variant="secondary"
                      onClick={() => void incident(item)}
                    >
                      Incident
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => void flag(item)}
                    >
                      Review
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => void announce(item)}
                    >
                      Announce
                    </Button>
                    <Button
                        variant="secondary"
                        onClick={() => void override(item)}
                      >
                        Device
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
              {!q.data?.items.length && (
                <tr>
                  <td colSpan={9} className="empty-row">
                    No active attempts are currently visible.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
