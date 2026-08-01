# API documentation

Interactive OpenAPI is available at `/api/v1/docs` outside restricted production environments. APIs use a standard envelope containing `success`, `message`, `data`, `error`, and `request_id`.

Key domains are `/auth`, `/students`, `/groups`, `/questions`, `/student/exams`, `/student/attempts`, `/student/results`, `/admin/live-attempts`, `/admin/results`, `/admin/reports`, and `/admin/dashboard`. Bearer access tokens authenticate requests; active-attempt endpoints additionally require `X-Attempt-Token` and `X-Device-ID`.

Never infer authorization from UI visibility. The API enforces roles, ownership, immutable status, and version lineage.
