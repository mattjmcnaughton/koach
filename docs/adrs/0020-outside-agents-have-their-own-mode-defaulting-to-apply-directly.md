# Outside agents have their own mode, defaulting to Apply directly

**Status:** accepted (2026-12-02), with the core refactor plan Matt approved · **Builds on:** ADR 0008, ADR 0012
**Supersedes:** the part of ADR 0012 where outside agents' writes follow the person's one agent mode
**Applies to:** T80 onward · **Constitution:** 2.1, 2.2, 3.4, 4.1 to 4.3 · **Plan:** core refactor 1.6 and 4.1, T80

Matt, 2 Dec: *"The agent should basically be able to do anything that is
available via the MCP / api. It should be able to use the app, just like we do
with accanto."* Until now one agent mode governed Koach's built-in agent and
every outside agent alike, so a person who wanted the built-in agent to ask
first also made Claude Code offer every write as a card.

**Decision.**
- **Outside agents have their own mode,** `profiles.external_agent_mode`, apart
  from `agent_mode`, which stays the built-in agent's and its suggestion runs'.
  It applies to every API key and OAuth connection. The person sets it in You ›
  External agents; `PUT /api/agent-mode/external` is `PERSON_ONLY`, and no tool
  changes it. Agents read both in `read_profile`.
- **It defaults to Apply directly,** for every profile, new and existing.
  - **Apply directly:** an MCP write runs at once, through the same service
    operation and domain rules as a write from the app.
  - **Ask first:** each write is an offer of one write, on a Turn of its own
    (ADR 0012, unchanged).
  - **Read only:** every write is refused with `agent_mode_read_only`.
- **The order is unchanged** (ADR 0012): each MCP write locks its key or
  connection row, then reads the mode `FOR SHARE`, so a change waits for a
  write in flight. The audit row names the key or connection as `agent_id`.
- **Instructions and skills stay offers** over MCP in every mode but Read only
  (`ALWAYS_OFFERS`): they shape every later Turn, and a prompt injection
  reaching an outside agent should not rewrite them silently (ADR 0008's
  reason). Every offer's reply carries a `note` saying it waits in Koach.
- **Season setup** in Apply directly is ordinary creates with agent-chosen IDs;
  `offer_changes` stays for Ask first, or when the agent or person wants one
  card to review.
- **An outside agent's conversation** shows its mode, not the built-in one.

**Considered options**
- *Keep one mode for every agent:* rejected. It couples a choice about Koach's
  own chat to every connected app.
- *A mode per key or connection:* rejected for now. One setting is what Matt
  asked for; a per-connection override can come later without changing this.
- *Put it on `PATCH /api/profile`, as the plan's table says:* rejected. That
  route is `edit_profile`'s, so an agent could change its own limit; the mode
  stays on `/api/agent-mode`, which is `PERSON_ONLY`.

**Consequences**
- Migration 0037 adds the column (expand only, default `apply_directly`).
- `GET /api/agent-mode` and the profile return both modes; the consent page
  shows the outside agents' mode a new connection will write under.
