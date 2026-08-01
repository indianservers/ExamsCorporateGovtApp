# ExamSphere — MCQ Examination Platform

Phases 1–3 provide a production-oriented, mobile-first examination foundation: identity and candidate management, rotating sessions and RBAC, plus a secure Question Bank with authoring, review, approval, import, media, audit, and immutable version history. Exam scheduling, delivery, evaluation, monitoring, and reporting are intentionally outside Phase 3.

## Applications

| Service | Local URL | Purpose |
| --- | --- | --- |
| Admin | http://localhost:5173 | Administration and Question Bank |
| Student | http://localhost:5174 | Candidate portal |
| API | http://localhost:8000/api/v1 | Versioned REST API |
| API docs | http://localhost:8000/api/v1/docs | OpenAPI documentation |
| MySQL | localhost:3306 | MySQL 8 data store |

## Quick start

Docker Desktop with Compose v2 and ports 3306, 5173, 5174, and 8000 is required.

```bash
cp .env.example .env
docker compose up --build
```

Compose waits for MySQL, applies every Alembic migration, runs the idempotent development seed, and starts the API. Revisions `0002_identity` and `0003_question_bank` upgrade older Phase 1/2 databases in place.

```bash
docker compose down
```

Database records remain in `mysql_data`; uploaded Question Bank images remain in `media_data`. Use `docker compose down -v` only when intentionally deleting development data.

## Development users

Local development only—replace or remove these credentials in other environments.

| Portal | Username / email | Password | Role |
| --- | --- | --- | --- |
| Admin | `superadmin` / `superadmin@example.com` | `Admin@12345` | Super Admin |
| Admin | `examadmin` / `examadmin@example.com` | `ExamAdmin@123` | Exam Admin |
| Admin | `questionsetter` / `setter@example.com` | `Setter@12345` | Question Setter |
| Admin | `questionreviewer` / `reviewer@example.com` | `Reviewer@123` | Question Reviewer |
| Student | `student001` / `student@example.com` | `Student@123` | Student |

The seed also creates all seven roles, two subjects, and four sample topics:

```bash
docker compose exec api python -m app.database.seed
```

## Phase 3 Question Bank

- Single-correct, multiple-correct, and True/False questions with strict server-side answer and scoring validation.
- Metadata for subject, topic, subtopic, difficulty, marks, negative marks, partial marking, explanation, tags, source, internal notes, language, and images.
- Draft → review → approved/rejected/changes-requested workflow with creator self-review prevention.
- Approved edits return to draft and produce a new immutable version snapshot; all review decisions and material actions are audited.
- Access-aware filtering, pagination, bulk submit/archive, duplication, metadata export, and administrator answer previews.
- Staged CSV/XLSX imports with row-level validation, downloadable templates, and transactional draft creation.
- PNG/JPEG/WebP image uploads with byte limits, decoded-content checks, dimension limits, UUID storage names, hash deduplication, and traversal-safe paths.
- The explicit student serializer returns only displayable question and option fields. It excludes correctness, explanations, internal notes, review data, marks, and negative marks.

Primary Phase 3 endpoints:

- `/api/v1/question-bank/meta`
- `/api/v1/questions`
- `/api/v1/questions/{public_id}/submit`
- `/api/v1/questions/{public_id}/review`
- `/api/v1/question-reviews/queue`
- `/api/v1/question-imports`
- `/api/v1/media/images`
- `/api/v1/student/questions/{public_id}/preview`

The student preview endpoint is a serializer security boundary and only returns approved content. It is not an exam engine or a substitute for future exam assignment authorization.

## Security model

- Argon2 passwords; 15-minute access tokens and rotating, hashed refresh tokens by default.
- Administrative permissions are enforced by backend role dependencies and record-level ownership/status checks.
- Generated/reset passwords force replacement before protected business APIs are usable.
- Failed authentication, session lifecycle, password operations, imports, media, question edits, workflow transitions, and bulk actions are audited.
- Secrets, token lifetimes, CORS origins, database settings, upload limits, and storage paths are environment-driven through `MCQ_` variables.
- API records expose UUID `public_id` values while internal numeric keys support efficient joins.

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

## Development commands

From the repository root:

```bash
npm install
npm run typecheck
npm run build
```

Backend checks:

```bash
docker compose exec api pytest -q
docker compose exec api alembic current
docker compose exec api alembic upgrade head
```

For backend-only development, use Python 3.12+, install `services/api` with its test extra, set `MCQ_DATABASE_URL`, and run Uvicorn. The service dependencies include Pillow, Bleach, and openpyxl for secure media, rich-text sanitization, and XLSX handling.

## Repository structure

```text
mcq-exam-platform/
├── apps/
│   ├── admin/                  # React/Vite administration portal
│   └── student/                # React/Vite candidate portal
├── services/
│   └── api/                    # FastAPI, Alembic, persistence, tests
├── packages/
│   ├── shared-types/
│   ├── shared-ui/
│   └── shared-config/
├── infrastructure/nginx/
├── docker-compose.yml
└── .env.example
```

## Phase boundary

Phase 3 does not implement exam creation, scheduling, assignment, live attempts, proctoring, answer submission, scoring, result publication, or analytics. Question Bank approval is content readiness only.
