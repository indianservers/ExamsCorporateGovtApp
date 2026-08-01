# State diagrams

Exam version: `draft → published → active → closed`; any non-final version may be cancelled.

Attempt: `not_started → starting → in_progress → submitted`; timer expiry produces `auto_submitted`; system intervention may produce `paused_by_system`; administrative outcomes include `cancelled` and `invalidated`.

Evaluation: `pending_evaluation → evaluating → evaluated → published`; evaluation may be `withheld` or `cancelled`; approved correction creates `re_evaluation_pending → evaluating → evaluated` as a new version.

Result publication: evaluated → ranked when required → manual/immediate/scheduled publication → optional withholding → corrected immutable re-evaluation → republish.
