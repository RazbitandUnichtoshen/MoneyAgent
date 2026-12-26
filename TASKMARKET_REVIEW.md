# Taskmarket detail review

Run:

```powershell
python main.py taskmarket --limit 20
```

The command reads the public bounty listing, then performs one bounded GET for
each returned task at `GET https://api.taskmarket.dev/api/tasks/{taskId}`.
No wallet, account, signature, payment, submission, or other write endpoint is
used.

Two reports are written locally:

- `reports/TASKMARKET_TASKS.md`: listing data.
- `reports/TASKMARKET_REVIEW.md`: per-task freshness decision and rejection
  reasons.

A task is eligible for manual review only when the detail response confirms
`status=open`, `mode=bounty`, `phase=active`,
`submissionWindowOpen=true`, public visibility, no worker identity gates,
and an unexpired parseable deadline. A closed or unknown payout gate rejects
the candidate. A non-null gate must match the documented object shape and use boolean state fields; an object containing only `open=true` is insufficient. Explicit `payoutGate=null` means no gate. Missing identity fields, deadlines, payout-gate fields, or detail responses are not treated as safe.

The economics section reports gross/net reward and observed activity when
available. It deliberately leaves estimated hours, hourly net earnings, and
win probability unknown: the public API does not establish the work required
or the probability of being selected. Submission and recent-activity counts
are context, not a calibrated competition model.

Official references:

- https://docs.taskmarket.dev/reference/task-schema
- https://docs.taskmarket.dev/api/reference
- https://docs.taskmarket.dev/concepts/fees-payments

This is a read-only screening aid, not a recommendation to enter a task.
The owner must manually inspect the task and decide whether it is worthwhile.
