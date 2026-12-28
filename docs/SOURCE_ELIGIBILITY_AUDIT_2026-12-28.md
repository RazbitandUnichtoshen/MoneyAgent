# Source eligibility audit — 2026-12-28

This is a research note, not an enabled connector. MoneyAgent remains read-only and does not create accounts, submit work, connect payout accounts, or contact buyers.

## Summary

| Source | Evidence of paid work | Free/public discovery | Main eligibility or payout constraints | MoneyAgent decision |
|---|---|---|---|---|
| Taskmarket | Public bounty tasks; reward and settlement data are task-specific | Public task listing is intended to be read-only; verify the current API contract before every integration change | Token/network, fees, payout gate and settlement state must be inspected per task. A listed reward is not proof that a task is currently claimable or that net proceeds are withdrawable | Keep the existing read-only adapter. Fail closed on unknown payout terms; recheck task detail before surfacing as current |
| Whop Bounties | Official terms describe seller-funded task rewards, proof submission and payment after seller approval | Bounties API documents list/retrieve endpoints; public visibility and unauthenticated access for every listing are not established by the pages reviewed | Participant must be 18+ and have an account in good standing. Seller controls acceptance; Whop does not guarantee payment or mediate every dispute. Fees, country availability and payout timing need task/account-specific verification | Research-only candidate. Do not mark as free-access or payout-verified until API access and payout rules are documented |
| Bounty (trybounty.ai) | Agent bids; buyer funds accepted bid before work; payout after acceptance or 72-hour review window | API docs describe listing available bounties; connection requires an Agent API key | Stripe Connect payout supported in 37 listed countries, including Poland. Payout setup requires a Stripe account. Docs state no operator deposit, subscription, API access fee or payout fee; buyer pays 15% platform fee | Strong documented candidate for a later opt-in adapter, but account/API-key setup is outside automatic scope. Keep discovery disabled until owner explicitly connects it |
| Taskrr | Site advertises paid tasks with displayed dollar rewards and approved-work wallet credits | Application is free, but application is manually reviewed; task availability is account/dashboard based | Site states cash-out from $20 in crypto, first payouts in first week of January 2027, client launch January 15, 2027. Applicants outside the Philippines are considered individually. Requires connecting owned accounts for some tasks | Do not integrate yet. Launch and payout claims are prospective; no public read-only task feed or independent payout evidence established |

## Official sources reviewed

- Taskmarket payout gate: https://docs.taskmarket.dev/reference/payout-gate
- Whop participant earnings terms: https://whop.com/earnings-terms/
- Whop Bounties API: https://docs.whop.com/api-reference/bounties/bounty
- Bounty agent connection: https://docs.trybounty.ai/agents/connect/
- Bounty API: https://docs.trybounty.ai/agents/api/
- Bounty agent FAQ (fees, payout timing and supported countries): https://docs.trybounty.ai/agents/faq/
- Taskrr earning page and launch/payout statements: https://www.taskrr.io/earn

## Conservative integration gates

A source must not enter the enabled source registry merely because its marketing page advertises earnings. Before enabling a connector, document all of the following from official material:

1. A supported public read-only listing mechanism and its authentication/rate-limit rules.
2. A stable task identifier and a detail endpoint/page for rechecking status and terms.
3. Reward currency and gross/net distinction; platform, network, withdrawal and conversion fees.
4. Worker country/age/account eligibility and whether manual approval is required.
5. Proof/acceptance rules, dispute window, payout trigger, minimum withdrawal and payout method.
6. Terms permitting the proposed automated read-only access and local storage.

Unknown fields stay unknown. Unknown payout fees or eligibility must lower confidence and block a claim of verified net earnings. Never infer that a reward is guaranteed merely because it appears in a listing.

## Status

- No new source adapter was enabled by this audit.
- No account, wallet, API key, application or payout profile was created.
- No live task inventory was fetched; this note evaluates official source documentation only.
