# Architecture

Nginx terminates HTTPS and routes `/admin`, `/student`, and `/api`. Stateless React bundles call the FastAPI API. MySQL is authoritative for identity, exams, attempts, answers, evaluations, publications, incidents, exports, and audit records. Redis stores only rate-limit/cache/job coordination and worker heartbeat data. The worker performs expiry and scheduled-publication checks.

Request flow: Client → Nginx → FastAPI → RBAC/object authorization → MySQL transaction. Correct-answer snapshots remain server-side until a published result explicitly permits review.

Database domains: identity → immutable question versions → immutable exam versions/assignments → attempts/answers/events → evaluations/question scores → publications/ranks/incidents/exports. Foreign keys and versioned unique constraints preserve lineage.
