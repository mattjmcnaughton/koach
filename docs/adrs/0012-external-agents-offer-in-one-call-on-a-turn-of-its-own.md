# External agents offer in one call, on a Turn of its own

**Status:** default (recommendation), awaiting Matt: proposed by the AI 2026-11-29 and adopted as the default R3 builds to while the owner is away; the owner may veto it; built in T59 (2026-11-29), except the `ALWAYS_OFFERS` tools, which wait on R2 T52 · **Builds on:**
ADR 0008, ADR 0009, D15 · **Partly superseded by:** ADR 0020 (T80): outside
agents have their own mode, defaulting to Apply directly; Ask first below is
that mode's
**Applies to:** R3 onward · **Constitution:** 2.1, 2.2, 3.4, 4.1 to 4.3, 8.2 · **PRD:** AGT-1, AGT-2, AGT-20, PLAT-5, PROP-3, PROP-5 · **TDD:** [R3](../technical/tdd-r3.md) 6 and 7, D37 to D39

R2's offers gather the writes an agent drafts in one Turn and open when the Turn
ends (ADR 0009). The built-in agent's reply gives that boundary. An external agent
over MCP has none: its calls are independent requests, saved on one Turn per hour
(R1 TDD 8a). So R2 kept offers off MCP and refused external agents' writes in Ask
first. R3 brings Ask first and season setup as one offer to external agents.

**Decision.**
- **An external agent's offer is drafted whole in one call.** `offer_changes` over
  MCP takes an `id` the agent chooses, a title, a short message, and the list of
  writes, whose creates carry IDs the agent chose so later writes can refer to
  them. It is checked as R2 checks a draft, with one dry run over the whole list,
  and opens at once.
- **Each such offer has a Turn of its own,** with the agent's message as its text,
  so the card sits under the agent's explanation at the moment it was made. The
  hourly Turn keeps the agent's reads and direct writes.
- **In Ask first a plain write is an offer of one write,** on a Turn of its own. An
  identical open offer from the same agent is returned instead of drafted again,
  so retries make one card. Writes that depend on each other must come together
  through `offer_changes`.
- **Limits:** at most 50 writes in an offer (R2), and at most 20 open offers per
  external agent. Revoking an agent closes its open offers.
- **Applying is unchanged:** only the person, in a signed-in browser, whole or not
  at all (ADR 0009).

**Considered options**
- *Gather an agent's writes into an open draft until it calls "submit" or goes
  quiet:* rejected. It needs state across stateless requests, and an agent that
  never submits strands a half-made offer.
- *Gather writes by the hourly Turn:* rejected. It groups unrelated requests into
  one card and opens it at an arbitrary time.
- *In Ask first, refuse plain writes and require `offer_changes`:* rejected as the
  default. It breaks agents that do not know Koach's tools well, where a one-write
  card still lets the person say yes.

**Consequences**
- `offer_changes`, `read_offers` and `read_offer` join MCP; `offers` gains an input
  digest.
- R2's `agent_mode_ask_first_mcp` refusal is removed.
- A confirm write inside an offer takes its basis from the preview when drafted,
  so an agent can offer a program the same offer creates (TDD R3 7.2).
- Season setup needs no tool or table of its own: it is an `offer_changes` call.
- An external agent's writes take turns: each MCP write locks its key or
  connection row before reading the mode, so its offers count and find each
  other in order, and a revoke waits for a write in flight.
