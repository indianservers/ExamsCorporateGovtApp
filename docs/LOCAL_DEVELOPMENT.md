# Local development

Copy `.env.example` to `.env`, choose unique local credentials, then run `docker compose up --build`. Admin runs on port 5173, Student on 5174, and API/OpenAPI on 8000. Apply schema changes with `alembic upgrade head`; seed only development environments with `python -m app.database.seed`.

Validate with `npm run typecheck`, `npm run build`, and `pytest -q`. SQLite is supported for isolated tests; MySQL 8.4 is the production authority.
