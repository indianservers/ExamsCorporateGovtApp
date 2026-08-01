# Database diagram

```text
users ──< roles / profiles / groups
  │
  ├──< exam_assignments >── exam_versions ──< exam_sections
  │                              │
  │                              └──< exam_version_questions >── question_versions
  └──< exam_attempts
          ├──< attempt_questions ──< attempt_question_options
          ├──< attempt_answers
          ├──< attempt_events / exam_incidents
          └──< attempt_evaluations ──< attempt_question_scores
                         ├── result_ranks
                         └── result_publications / result_export_jobs
```

MySQL foreign keys, unique version constraints, public identifiers, and indexed lookup columns protect lineage and common access paths. Redis contains no authoritative exam records.
