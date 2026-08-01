import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  Award,
  CheckCircle2,
  Eye,
  FileCheck2,
  Medal,
  Printer,
} from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { Badge, Button, Card, PageHeader, useAuth } from "@exam/shared-ui";
type Envelope<T> = { data: T };
export function StudentResultsPage() {
  const { api } = useAuth();
  const nav = useNavigate();
  const q = useQuery({
    queryKey: ["student-results"],
    queryFn: async () =>
      (await api.get<Envelope<{ items: any[] }>>("/student/results")).data.data
        .items,
  });
  return (
    <>
      <PageHeader
        eyebrow="Official outcomes"
        title="Published results"
        description="Only results released by your examination authority are shown here."
      />
      <div className="student-result-grid">
        {q.data?.map((item) => (
          <Card key={item.evaluation_public_id} className="student-result-card">
            <div className="exam-card-top">
              <Badge tone="success">Published</Badge>
              <code>{item.exam_code}</code>
            </div>
            <h2>{item.exam_title}</h2>
            <p>
              Attempt {item.attempt_number} · Submitted{" "}
              {new Date(item.submitted_at).toLocaleString()}
            </p>
            <div className="student-result-score">
              {item.score != null && (
                <span>
                  <strong>
                    {item.score}/{item.total_marks}
                  </strong>
                  <small>Official score</small>
                </span>
              )}
              {item.percentage != null && (
                <span>
                  <strong>{item.percentage}%</strong>
                  <small>Percentage</small>
                </span>
              )}
              {item.rank != null && (
                <span>
                  <strong>#{item.rank}</strong>
                  <small>Rank</small>
                </span>
              )}
            </div>
            {item.pass_status && (
              <Badge
                tone={item.pass_status === "passed" ? "success" : "warning"}
              >
                {item.pass_status}
              </Badge>
            )}
            <Button
              onClick={() => nav(`/results/${item.evaluation_public_id}`)}
            >
              <Eye size={16} />
              View result
            </Button>
          </Card>
        ))}
        {!q.data?.length && (
          <Card className="empty-card">
            <Award />
            <h2>No published results</h2>
            <p>
              Evaluated results remain private until your examination authority
              publishes them.
            </p>
          </Card>
        )}
      </div>
    </>
  );
}
export function StudentResultDetailPage() {
  const { evaluationId } = useParams();
  const { api } = useAuth();
  const nav = useNavigate();
  const q = useQuery({
    queryKey: ["student-result", evaluationId],
    queryFn: async () =>
      (await api.get<Envelope<any>>(`/student/results/${evaluationId}`)).data
        .data,
  });
  const data = q.data;
  if (!data) return <Card>Loading published result…</Card>;
  return (
    <>
      <PageHeader
        eyebrow={`${data.exam.code} · Attempt ${data.attempt.number}`}
        title={data.exam.title}
        description={`Submitted ${new Date(data.attempt.submitted_at).toLocaleString()}`}
        action={
          <div className="result-actions">
            <Button variant="secondary" onClick={() => nav("/results")}>
              <ArrowLeft size={16} />
              All results
            </Button>
            <Button variant="secondary" onClick={() => window.print()}>
              <Printer size={16} />
              Print
            </Button>
          </div>
        }
      />
      <Card className="result-hero">
        <span className={data.score.pass_status === "passed" ? "pass" : "fail"}>
          {data.score.pass_status === "passed" ? (
            <CheckCircle2 />
          ) : (
            <FileCheck2 />
          )}
        </span>
        <div>
          <Badge
            tone={data.score.pass_status === "passed" ? "success" : "warning"}
          >
            {data.score.pass_status || "Published"}
          </Badge>
          <h2>
            {data.score.marks_obtained != null
              ? `${data.score.marks_obtained} / ${data.score.total_marks}`
              : "Result published"}
          </h2>
          <p>
            {data.score.percentage != null
              ? `${data.score.percentage}% official percentage`
              : "Score visibility is restricted by the examination authority."}
          </p>
        </div>
        {data.score.rank != null && (
          <div className="rank-medal">
            <Medal />
            <strong>Rank #{data.score.rank}</strong>
          </div>
        )}
      </Card>
      {data.sections && (
        <Card>
          <div className="card-heading">
            <div>
              <h2>Section performance</h2>
              <p>Your official section-level result</p>
            </div>
          </div>
          <div className="student-section-grid">
            {data.sections.map((item: any) => (
              <div key={item.section}>
                <strong>{item.section}</strong>
                <span>
                  {item.marks_obtained}/{item.maximum_marks}
                </span>
                <small>
                  {item.percentage}% · {item.correct} correct ·{" "}
                  {item.unanswered} unanswered
                </small>
              </div>
            ))}
          </div>
        </Card>
      )}
      {data.questions && (
        <Card>
          <div className="card-heading">
            <div>
              <h2>Answer review</h2>
              <p>Content shown according to examination visibility settings</p>
            </div>
          </div>
          <div className="student-answer-review">
            {data.questions.map((item: any, index: number) => (
              <article key={index}>
                <div>
                  <Badge
                    tone={
                      item.answer_status === "correct" ? "success" : "warning"
                    }
                  >
                    {item.answer_status.replaceAll("_", " ")}
                  </Badge>
                  <strong>Question {index + 1}</strong>
                  <span>
                    {item.marks_awarded}/{item.maximum_marks}
                  </span>
                </div>
                <p>{item.question}</p>
                <small>{item.scoring_reason}</small>
                {item.correct_answer && (
                  <code>Correct answer: {item.correct_answer.join(", ")}</code>
                )}
                {item.explanation && <p>{item.explanation}</p>}
              </article>
            ))}
          </div>
        </Card>
      )}
    </>
  );
}
