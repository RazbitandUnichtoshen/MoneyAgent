# make.fun entry-fee eligibility

MoneyAgent must not spend funds or enter a competition automatically.

The public board exposes `entryFeeUsd` separately from `entryFeesUsd` (aggregate entrant contributions). These values must not be conflated. The per-entry fee is the relevant field for a no-spend eligibility check; the aggregate is descriptive only and must never be treated as the amount an individual entrant pays.

Conservative interpretation:

- `entryFeeUsd = 0`: no entry fee is indicated by this field.
- `entryFeeUsd > 0`: entry requires a payment; keep the listing informational and do not classify it as a no-cost candidate.
- Missing, malformed, negative, or non-finite values: entry cost is unknown/invalid; require manual verification and do not assume free entry.
- `entryFeesUsd` is an aggregate pool contribution field, not a substitute for `entryFeeUsd`.

The current normalizer displays both fields but does not yet enforce this policy in candidate ranking. This is a known implementation gap, not a claim that paid-entry competitions are blocked. No wallet, payment, signature, entry, or submission action is permitted.

Official public API specification: https://github.com/makedotfun/makefun-api-docs/blob/main/openapi/openapi.public.json
