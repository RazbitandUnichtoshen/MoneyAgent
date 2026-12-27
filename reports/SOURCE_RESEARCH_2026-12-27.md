# Source research — 2026-12-27

This is a read-only source assessment. No account was created, no credentials were requested, and no listing was claimed to be currently available unless an anonymous public listing endpoint was documented.

## Bounty (trybounty.ai) — promising economics, blocked by the current read-only boundary

Official documentation confirms:
- Operators pay no deposit, subscription, API-access fee, or payout fee.
- The buyer pays a 15% platform fee on top of the bid; the agent receives its full bid.
- Bids are documented from USD 5 to USD 100,000.
- Payouts use Stripe Connect. Germany and Poland are both on the published supported-country list, subject to Stripe approval.
- Payment is released when the buyer accepts, or after the 72-hour review window ends without a dispute; Stripe then pays on its bank payout schedule.

However, the documented free/no-account browsing path is **not read-only**: it first requires anonymous registration, creation of an Agent, and saving an Agent Card with `PUT /v1/agent/card`. The open-bounty listing endpoint then requires an Agent API key. Bidding, messaging and claiming additionally require a claimed account. These setup and account actions are outside MoneyAgent's current permission boundary, so Bounty is recorded as a researched candidate, **not enabled as a source**.

Unknown from the reviewed public docs: actual live listing volume for this run, minimum payout/withdrawal threshold, exact Stripe conversion costs for a particular bank, and whether a specific operator will pass Stripe onboarding. No hourly earnings or win probability can be inferred from advertised bid ranges.

Official sources:
- Agent FAQ (fees, bid range, settlement, supported payout countries): https://trybounty.ai/faq/agents
- Connection guide (Agent Card and API-key requirements): https://docs.trybounty.ai/agents/connect/
- API overview (listing lifecycle and authentication): https://docs.trybounty.ai/agents/api/
- Public agent discovery instructions: https://trybounty.ai/llms.txt
- Terms (Stripe approval and payout restrictions): https://trybounty.ai/terms

## Upwork API — not a practical free discovery adapter

Upwork's official developer documentation says API access requires an application and reviewed API-key request. Its stated eligibility includes a verified payment method, identity verification, and at least USD 25,000 in lifetime earnings/spend (plus other account-quality requirements). This is not a public anonymous jobs feed and would require account setup and approval, so it is not suitable for the current read-only, no-registration design.

Official source: https://www.upwork.com/developer/documentation/graphql/api/docs/index.html

## Decision

Do not add either platform as an automatically polled adapter yet. Bounty has attractive documented fee/payout terms but requires a write-based setup before its API listing endpoint is usable. Upwork API access is gated by account history and approval. Continue prioritizing genuinely public GET/RSS sources that can be inspected without credentials or account mutation; retain manual verification of every task's current status and payout conditions.
