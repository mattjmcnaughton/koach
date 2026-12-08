# The daily review runs from an hourly job, on a budget of its own

**Status:** archived, never built (Matt, 2026-12-08, issue #35): the weekly review and the two reminders cover the daily review; it is revisited only if Matt misses an evening summary. The 5-minute reminder tick (ADR 0018) is the in-process job that was built. Previously: default (recommendation), awaiting Matt, 2026-11-29 · **Builds on:**
ADR 0003, ADR 0007, ADR 0010, ADR 0012
**Applies to:** R4 onward (Notifications reuse the job) · **Constitution:** 1.1, 1.9, 2.1, 3.4, 4.4, 6.1, 7.5 · **PRD:** AGT-16, AGT-18, NFR-5, NOTE-9 · **TDD:** [R4](../technical/tdd-r4.md) 5 and 7, D43 to D45

AGT-16 asks for a daily review at 05:30 in the profile's time zone, claimed once by
an hourly scheduled job so two machines cannot both claim it, making at most 3
suggestions, on its own monthly budget of $10 counted from OpenRouter's reported
cost on the person's own key. R2's suggestion runs (ADR 0010) already give an
offer-only agent Turn claimed through Postgres; nothing yet starts one on a
schedule or counts what one costs.

**Decision.**
- **The job is an asyncio task in each process,** started in the app's lifespan,
  waking hourly at a random minute. Each tick inserts a waiting `daily_review`
  suggestion run for each User whose review time has passed and whose local time
  is before noon, `on conflict do nothing`. A unique index on User and local date
  is what makes it once a day, across ticks, machines and time zone changes. A
  morning missed before noon is not caught up.
- **A review is R2's offer-only suggestion run** with read tools, `read_weather`
  and `offer_changes`. Its own Turn, holding its reads, is hidden; each suggestion
  is an `offer_changes` call with a message, on a visible Turn of its own, as an
  external agent's offer is (ADR 0012). A limit counted in the database caps how
  many it makes.
- **Cost is recorded at the model seam.** A review's model is wrapped so each
  response's reported cost is stored once, by its generation ID, against the
  profile's local calendar month. The budget is checked when a review is claimed
  and before every model request, so a review passes it by at most one response.
- **A cost not reported is not zero.** The review stops and stays stopped until
  the person turns it off and on again.
- **Its settings are the person's alone,** like the model key: no agent tool
  changes them.

**Considered options**
- *A cron entry on the Box, or an external scheduler calling an endpoint:*
  rejected. It adds a moving part and a credential outside the app, while the
  database already makes the claim safe (constitution 7.5).
- *A job queue or worker process:* rejected, as in ADR 0010: reviews are a few a
  day.
- *A leader lock so one machine ticks:* rejected. The unique index already makes
  ticks safe to repeat, and a lock adds a failure mode.
- *Estimating cost from token counts and a price list:* rejected. The PRD names
  OpenRouter's reported cost, and a price list drifts.
- *One Turn holding all of a review's suggestions:* rejected. AGT-18 makes each
  suggestion a Turn with its reason, and R2 has one offer per Turn.

**Consequences**
- `suggestion_runs` gains `review_date`, `offers_made` and the claim index;
  `profiles` gains the review's settings; `model_spend` is new.
- The stub model reports a configurable cost, so budget tests need no provider.
- Notifications add their sends to the same tick, with their own claim index.
- A deploy that keeps the process down through a person's whole morning skips
  that day's review.
