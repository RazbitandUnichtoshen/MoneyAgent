# make.fun entry-fee eligibility

MoneyAgent must not spend funds or enter a competition automatically.

The public board exposes `entryFeeUsd` separately from `entryFeesUsd` (aggregate entrant contributions). These values must not be conflated. The per-entry fee is the relevant field for a no-spend eligibility check; the aggregate is descriptive only and must never be treated as the amount an individual entrant pays.

The normalizer now emits `entry_fee_status`:

- `free`: a finite, non-negative value exactly equal to zero; the API field indicates no entry fee.
- `paid`: a finite value greater than zero; this is not a no-cost candidate.
- `unknown`: missing, boolean, malformed, negative, NaN or infinite input. Never assume free.

The original normalized amount is retained as `entry_fee_usd` for free and paid values; unknown values are rendered as `unknown`. Reports show the classification explicitly. This classification is informational and does not enter, pay, or claim a competition. A zero fee in this field does not prove that there are no other costs (for example, wallet/network or tax costs); those remain outside this field and must not be guessed.

`entryFeesUsd` is an aggregate pool contribution field, not a substitute for `entryFeeUsd`.

Official public API documentation:
- https://github.com/makedotfun/makefun-api-docs
- https://github.com/makedotfun/makefun-api-docs/blob/main/openapi/openapi.public.json

No wallet, payment, signature, entry, or submission action is permitted.
