# Architecture decision records

Significant decisions that outlive a single TDD (constitution 7.6). Each states its
status and date, the decision, the options considered and its consequences, and is
agreed with the project owner. A later ADR can supersede an earlier one; neither is
edited to change its meaning.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-sign-in-with-oidc-and-revocable-sign-ins.md) | Sign in with OIDC, keep a revocable Sign-in per browser, and admit Users from an allowlist | Accepted 2026-10-23 |
| [0002](0002-host-postgres-on-neon-without-backups.md) | Host Postgres on Neon and keep no backups | Accepted 2026-10-23 |
| [0003](0003-build-agents-with-pydantic-ai-behind-one-model-seam.md) | Build agents with pydantic-ai behind one OpenRouter seam | Accepted 2026-10-23 |
| [0004](0004-stream-agent-replies-with-server-sent-events.md) | Stream agent replies with server-sent events and save every Turn; a reply outlives a dropped connection | Accepted 2026-10-23, amended 2026-11-29 |
| [0005](0005-shared-write-path.md) | One write path: trigger-written audit log, soft delete, repeat-safe writes | Accepted 2026-10-23 |
| [0006](0006-store-kinds-as-class-tables.md) | Store entry kinds and plan item kinds as class tables | Accepted 2026-10-23 |
| [0007](0007-per-user-model-keys.md) | Bill each User's model calls to their own OpenRouter key, provisioned with a limit or pasted | Accepted 2026-11-28 |
| [0008](0008-agents-can-do-what-the-api-does.md) | Agents can do what the API does, as the agent mode allows; only `PERSON_ONLY` operations, including Instructions and skills, need the person | Accepted 2026-11-29; two parts await the owner |
| [0009](0009-offers-wait-in-the-conversation-and-apply-whole.md) | Offers wait in the conversation as tool calls not yet run, with server-written lines, and apply whole, once, only by the person | Default (recommendation), awaiting Matt, 2026-11-29 |
| [0010](0010-suggestion-runs-start-agent-turns-that-only-offer.md) | Suggestion runs start agent Turns, claimed once, that can only offer | Default (recommendation), awaiting Matt, 2026-11-29 |
| [0011](0011-koach-is-the-oauth-server-for-its-mcp-server.md) | Koach is the OAuth authorization server for its MCP server, following aleph: metadata documents, PKCE, connections as API key rows, tokens only at `/mcp` | Default (recommendation), awaiting Matt, 2026-11-29 |
| [0012](0012-external-agents-offer-in-one-call-on-a-turn-of-its-own.md) | External agents offer in one call, on a Turn of its own; in Ask first a plain write is a one-write offer | Default (recommendation), awaiting Matt, 2026-11-29; built in T59 |
| [0013](0013-forecasts-from-open-meteo-for-a-city-level-home-location.md) | Forecasts and place search come from Open-Meteo, from the server, for a home city stored rounded to 0.01° | Default (recommendation), awaiting Matt, 2026-11-29 |
| [0014](0014-the-daily-review-runs-from-an-hourly-job-on-its-own-budget.md) | The daily review runs from an hourly in-process job, once per User and date, on a budget counted from OpenRouter's reported cost | Default (recommendation), awaiting Matt, 2026-11-29 |
| [0015](0015-sessions-link-to-the-goals-they-served-with-one-focus.md) | Sessions link to the goals they served, with one focus; defaults come from the plan and the achievements a session can move, never a state | Accepted 2026-12-02 (core refactor plan, T72) |
| [0016](0016-sessions-in-progress-live-on-the-server.md) | Sessions in progress live on the server: each tick saves, nothing reads them until Finish, which writes the outcome | Accepted 2026-12-02 (core refactor plan, T74) |
| [0017](0017-conversations.md) | Several conversations, each the agent's whole memory; Tell Koach resumes the last if under 2 hours old; one per external agent and per suggestion run | Accepted 2026-12-02 (core refactor plan, T81) |
| [0018](0018-reminders-over-web-push-from-an-in-process-tick.md) | Reminders go over Web Push, ported from Aleph, from a 5-minute in-process tick that claims each one once a day and keeps Neon asleep between them | Accepted 2026-12-02 (core refactor plan, T79) |
| [0019](0019-charts-are-drawn-from-log-queries.md) | The agent's charts come from a log query it names, never from numbers it sends; the shown series is kept on the tool call; replies render a safe Markdown subset | Accepted 2026-12-02 (core refactor plan, T86) |
| [0020](0020-outside-agents-have-their-own-mode-defaulting-to-apply-directly.md) | Outside agents have their own mode, defaulting to Apply directly; Instructions and skills stay offers | Accepted 2026-12-02 (core refactor plan, T80) |
| [0021](0021-reports-become-public-github-issues.md) | Reports become public GitHub issues with only the note, screen and route; the token stays a Box secret; only the person files one | Superseded by 0022, 2026-12-07 |
| [0022](0022-reports-are-kept-as-the-persons-own-data.md) | Reports are kept in Koach as the reporting User's own data, with only the note, screen and route; filing and listing are person-only | Accepted 2026-12-07 (issue #34); agent reading awaits the owner |
