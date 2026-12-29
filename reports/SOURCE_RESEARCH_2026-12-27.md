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

## GitHub public issues — technically readable, not yet a verified paid-work source

The GitHub REST API permits unauthenticated requests for public data, with a primary limit of 60 requests per hour per originating IP. Search endpoints have separate, more restrictive limits, so a broad issue-search poller would need its own conservative pacing and explicit handling of 403/429 responses. GitHub recommends fixed, infrequent polling and honoring rate-limit headers.

The Issues API returns both issues and pull requests; entries with a `pull_request` field must not be mistaken for standalone work requests. An open issue, a `bounty` label, or a dollar amount mentioned in issue text does **not** establish that a requester has funded a reward, that the reward is still available, or that a contributor can receive payment. Those facts would need repository-specific evidence and a current human check.

Decision: GitHub is a technically viable anonymous discovery surface, but not a verified source of real paid tasks by itself. Do not rank ordinary issues as paid opportunities or infer payment from labels/text. A future adapter should only emit low-confidence leads when explicit reward evidence and a current open state are both present, preserve the original issue URL, exclude pull requests, and mark funding/payout terms unknown unless independently documented. No adapter is enabled in this change.

Official documentation checked 2026-12-28:
- REST API rate limits: https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
- Issues API (including issue/PR distinction): https://docs.github.com/en/rest/issues/issues
- REST API best practices (polling and rate-limit handling): https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api


## Whop Bounties — paid tasks exist, but API discovery is authenticated

The current official Bounties API describes bounties as paid tasks whose reward is held in escrow when published; workers submit proof and accepted submissions are paid until winner slots fill. The list endpoint supports lifecycle filters including `open`, country filtering, pagination, and fields such as `net_reward_amount`, `gross_reward_amount`, `spots_remaining`, and `allowed_country_codes`. This is useful metadata for a future quality/freshness evaluator.

However, the official GET List Bounties reference explicitly requires an Authorization bearer credential (account API key, account access token, or user OAuth token) and the `bounty:basic:read` scope. It lists bounties visible to that credential, not an anonymous public feed. Therefore Whop cannot currently be added as a no-account, read-only discovery adapter. Do not attempt token creation, account setup, or credentialed access under the present permissions.

The official Earnings Terms say participants must be at least 18 and have a Whop account in good standing; payment follows seller approval of satisfactory proof. The reviewed public material does not establish a guaranteed review duration, a universal net payout for every bounty, or the user's applicable withdrawal/conversion costs. Treat those as unknown and evaluate the per-bounty net reward and remaining winner slots only if a permitted public listing source becomes available.

Decision: record Whop as a researched paid-work marketplace, **not enabled**. Reconsider only if Whop documents an anonymous public listing endpoint or the owner separately authorizes credentialed read-only access. No account or credential action was taken.

Official documentation checked 2026-12-29:
- Bounties API overview: https://docs.whop.com/api-reference/bounties/bounty
- GET List Bounties (authentication and scopes): https://docs.whop.com/api-reference/bounties/list-bounties
- Earnings Terms: https://whop.com/earnings-terms/
