# ExamSphere — Production MCQ Examination Platform

ExamSphere is a production-oriented, mobile-first examination platform. The repository currently delivers identity and student administration, secure Question Bank workflows, immutable exam delivery, the server-authoritative Student Examination Attempt Engine, and Phase 6 evaluation and result operations.

Official scoring is performed exclusively by the backend from immutable question, answer-key, marks, negative-marking, and scoring-rule snapshots. Evaluation versions are auditable and earlier versions are never overwritten.

## Applications

| Service | Local URL | Purpose |
| --- | --- | --- |
| Admin | http://localhost:5173 | Administration, evaluation, publication, exports, incidents, and live monitoring |
| Student | http://localhost:5174 | Assigned exams, secure attempts, receipts, and published results |
| API | http://localhost:8000/api/v1 | Versioned REST API |
| API docs | http://localhost:8000/api/v1/docs | OpenAPI documentation |
| MySQL | localhost:3306 | MySQL 8 persistence |

## Quick start

Docker Desktop with Compose v2 and ports 3306, 5173, 5174, and 8000 is required.

```bash
cp .env.example .env
docker compose up --build
```

Compose waits for MySQL, applies all Alembic migrations, runs the idempotent development seed, and starts the API. The API includes a background expiry worker; overdue active attempts are auto-submitted even when the student browser is closed.

```bash
docker compose down
```

Database records remain in `mysql_data`; uploaded Question Bank images remain in `media_data`. Use `docker compose down -v` only when intentionally deleting development data.

## Development users

These credentials are for local development only.

| Portal | Username / email | Password | Role |
| --- | --- | --- | --- |
| Admin | `superadmin` / `superadmin@example.com` | `Admin@12345` | Super Admin |
| Admin | `examadmin` / `examadmin@example.com` | `ExamAdmin@123` | Exam Admin |
| Admin | `questionsetter` / `setter@example.com` | `Setter@12345` | Question Setter |
| Admin | `questionreviewer` / `reviewer@example.com` | `Reviewer@123` | Question Reviewer |
| Student | `student001` / `student@example.com` | `Student@123` | Student |
| Student | `student002` / `student2@example.com` | `Student2@123` | Student |

The seed creates a published demonstration exam, three approved question versions, one section, and assignments for both students.

```bash
docker compose exec api python -m app.database.seed
```

## Phase 5 Attempt Engine

- Validates authentication, active student state, assignment ownership, revocation, publication state, server window, identity confirmation, declarations, maximum attempts, conflicting attempts, and device restrictions.
- Uses row locking and unique constraints to prevent duplicate attempts.
- Stores the exact question-version sequence and exact option sequence once at attempt start. Refreshing never reallocates or reshuffles.
- Calculates remaining time exclusively from `server_end_at` and current server time.
- Includes extra-time accommodations when establishing the immutable deadline.
- Auto-submits through request-time checks and a recurring backend expiry worker.
- Returns only attempt-safe question snapshots and stored option order. Correct flags, answer keys, explanations, internal notes, review history, and hidden scoring data are excluded.
- Autosaves with idempotency keys and optimistic `save_version` checks.
- Validates attempt ownership, question ownership, and every submitted option identifier.
- Rejects answer changes after submission or expiration.
- Supports controlled IndexedDB retry for temporary network failures while preserving the server as the only authority.
- Restores question order, options, saved answers, review flags, palette state, current question, and timer after refresh.
- Enforces previous-navigation, section-locking, clear-answer, review-marking, one-question-per-page, and single-device policies.
- Records focus, full-screen, network, answer-save, invalid-request, start, and submission events.
- Produces stable manual and automatic submission receipts.
- Provides authorized Admin live monitoring with progress, remaining time, last activity, approximate connection state, warning counts, and audited device overrides.

Browser focus and full-screen events are warning signals only. The platform does not claim that browser events provide perfect anti-cheating detection.

Primary Phase 5 endpoints:

- `GET /api/v1/student/exams`
- `GET /api/v1/student/exams/{assignment_public_id}/preflight`
- `POST /api/v1/student/exams/{assignment_public_id}/start`
- `GET /api/v1/student/attempts/{attempt_public_id}`
- `POST /api/v1/student/attempts/{attempt_public_id}/navigate`
- `PUT /api/v1/student/attempts/{attempt_public_id}/questions/{question_public_id}/answer`
- `POST /api/v1/student/attempts/{attempt_public_id}/events`
- `POST /api/v1/student/attempts/{attempt_public_id}/submit`
- `GET /api/v1/student/attempts/{attempt_public_id}/receipt`
- `GET /api/v1/admin/live-attempts`
- `POST /api/v1/admin/attempts/{attempt_public_id}/device-override`
- `POST /api/v1/admin/attempts/process-expired`

## Phase 6 Evaluation and Results

- Evaluates manual, automatic, and Admin-finalized submissions on the backend.
- Supports single-answer, true/false, exact-match multiple-answer, configurable partial scoring, negative marking, and pass thresholds.
- Preserves question-level response/key snapshots, awarded marks, scoring reasons, evaluation versions, and checksums.
- Provides Admin dashboards, candidate detail, ranking, publication/withholding, CSV/XLSX exports, and authorized re-evaluation.
- Provides students only published fields permitted by exam-version visibility settings.
- Enhances monitoring with section/progress status, incidents, notes, flags, announcements, and Admin review requests.

Primary endpoints include:

- `GET /api/v1/admin/results/exams`
- `GET /api/v1/admin/results/exams/{exam_version_public_id}`
- `GET /api/v1/admin/results/exams/{exam_version_public_id}/candidates`
- `POST /api/v1/admin/results/exams/{exam_version_public_id}/publish`
- `GET /api/v1/admin/results/exams/{exam_version_public_id}/export`
- `POST /api/v1/admin/results/attempts/{attempt_public_id}/re-evaluate`
- `GET /api/v1/student/results`
- `GET /api/v1/student/results/{evaluation_public_id}`
- `POST /api/v1/admin/attempts/{attempt_public_id}/incidents`

## Delivery data model

The repository baseline did not contain the assumed Phase 4 implementation, so migrations add the minimum immutable delivery contracts required by Phase 5:

- `exam_versions`
- `exam_sections`
- `exam_version_questions`
- `exam_assignments`

Phase 5 adds:

- `exam_attempts`
- `attempt_questions`
- `attempt_question_options`
- `attempt_answers`
- `attempt_events`
- `attempt_idempotency_keys`

Phase 6 adds:

- `attempt_evaluations`
- `attempt_question_scores`
- `result_publications`
- `result_ranks`
- `result_export_jobs`
- `exam_incidents`

Exam authoring and scheduling management screens are not recreated as part of Phase 5. The attempt engine consumes fixed published versions and assignments through these contracts.

## Security model

- Argon2 passwords and rotating, hashed refresh tokens.
- Backend role, ownership, assignment, status, and attempt-session enforcement.
- Separate hashed attempt-session tokens bound to generated device identifiers.
- Server-only timer, allocation, validity, and submission decisions.
- Rate limits for answer saves and attempt events, including suspicious invalid requests.
- UUID public identifiers at API boundaries and internal numeric keys for joins.
- Consistent request IDs and audit records for sensitive administrative operations.
- Environment-driven secrets, token lifetimes, CORS, database configuration, upload limits, and expiry-worker frequency.

API responses use a consistent envelope:

```json
{
  "success": true,
  "message": "Human-readable result",
  "data": {},
  "error": null,
  "request_id": "uuid"
}
```

## Development and validation

From the repository root:

```bash
npm install
npm run typecheck
npm run build
```

Backend:

```bash
docker compose exec api pytest -q
docker compose exec api alembic current
docker compose exec api alembic upgrade head
```

Migration sequence:

```text
0001_initial
→ 0002_identity
→ 0003_question_bank
→ 0004_exam_delivery
→ 0005_attempt_engine
→ 0006_evaluation_results
```

## Phase boundary

Phase 6 includes exact-match and partial multiple-answer scoring, negative marking, automatic evaluation, immutable re-evaluation versions, pass/fail calculation, section and subject analysis, ranking, controlled publication and withholding, student visibility rules, CSV/XLSX exports, enhanced monitoring, and incident management.

Phase 7 completes the repository-level production architecture. Infrastructure-specific domains, TLS certificates, secret-manager values, off-site backup destinations, and protected deployment credentials must be supplied by the operator.

## Production operations

Phase 7 adds advanced reports, dynamic dashboards, structured request logs, secure HTTP headers, liveness/readiness/metrics endpoints, a Redis-coordinated worker, production multi-stage containers, Nginx routing, protected CI/CD, backup/restore scripts, and a basic load test.

Operational documentation:

- [Architecture](docs/ARCHITECTURE.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Backup and disaster recovery](docs/BACKUP.md)
- [Security assumptions](docs/SECURITY.md)
- [Operations and troubleshooting](docs/OPERATIONS.md)
- [State diagrams](docs/STATE_DIAGRAMS.md)
- [Known limitations](docs/KNOWN_LIMITATIONS.md)
