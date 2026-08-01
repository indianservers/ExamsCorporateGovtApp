# Operations and troubleshooting

Health: `/api/v1/live` checks the process; `/api/v1/ready` checks MySQL, Redis, and the worker heartbeat; `/api/v1/health` checks API and database; `/api/v1/metrics` exposes Prometheus format.

If readiness fails, inspect structured logs by request ID, then verify MySQL connectivity, Redis authentication, worker heartbeat, migrations, storage permissions, and proxy headers. For stuck attempts, run the authorized expiry endpoint or restore the worker. For publication problems, confirm every submission is evaluated and ranking prerequisites are complete.

Roles: `super_admin` has full control; `exam_admin` manages students, exams, results, incidents, and publications; `question_setter` authors; `question_reviewer` approves; `invigilator` monitors without answer keys; `report_viewer` reads reports without question-level keys; `student` accesses only owned assignments, attempts, receipts, and published result fields.
