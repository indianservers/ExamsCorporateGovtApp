# Known limitations

- Organisation-specific email/SMS delivery providers require deployment adapters.
- PDF-ready reports use printable HTML; a dedicated PDF rendering worker is not bundled.
- Question average-time and discrimination metrics are returned only where sufficient event/evaluation data exists.
- This repository baseline did not contain the originally assumed Phase 4 exam-authoring UI; immutable exam delivery contracts and seed data are present, but a complete authoring scheduler remains an integration surface.
- Infrastructure-specific PITR, KMS, Sentry DSN, log shipping, and deployment credentials must be supplied by the operator.
