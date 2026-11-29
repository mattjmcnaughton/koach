# Agents can do what the API does, as the agent mode allows

**Status:** accepted (2026-11-29) · **Agreed with:** project owner, for the rule
itself. Proposed by the AI and awaiting the owner's yes: dropping "an agent changes
only what it recorded", and keeping Instructions and skills on `PERSON_ONLY` in R1.
**Applies to:** R1 onward · **Constitution:** 2.1, 3.1, 3.3, 4.1, 4.3 · **PRD:** AGT-8, AGT-13, AGT-20 to AGT-24, PLAT-4, PLAT-5 · **TDD:** 8, 8b, D22

Until now an agent could only record: entries, goal values, outcomes through
`fulfils`, check-ins and usual meals, and it could change only the entries it had
recorded itself. Changes to plans, targets, the season and the profile waited for
R2's offers, so in R1 the agent declined them. On 2026-11-29 the owner decided
otherwise, following accanto: *"The agent should basically be able to do anything
that is available via the MCP / api. It should be able to use the app, just like
we do with accanto."*

**Decision.**
- **One tool per API operation.** The tool catalog has a tool for every operation
  in `docs/openapi.json` except those on one named list, `PERSON_ONLY`, in
  `services/tools/__init__.py`. A test fails when an operation has neither a tool
  nor a place on that list, so every ticket that adds an operation adds its tool.
  The built-in agent and the MCP server register the same catalog (D15), so
  external agents get every tool too, except `ask_clarifying_question`.
- **The agent mode is the only limit on what an agent writes.** In Read only every
  agent write is refused. In Apply directly, the default, every catalog write runs
  at once. From R2, in Ask first, every agent write is an offer. No service checks
  who recorded a row before an agent changes it. An agent may change or delete what
  the person recorded, remove a usual meal, change the profile's units and time
  zone, and create, change or end seasons, goals, systems, habits, habit targets,
  exercises, templates and plan items, each through its ordinary service operation
  and its domain rules.
- **`PERSON_ONLY` stays out of every agent's reach.** These operations need the
  person in a signed-in browser, in every mode: the agent mode, API keys, the
  model key, `/api/auth/*` (Sign-ins and signing out), Delete all my data, access
  requests, the conversation's own routes (sending a Turn and reading the
  conversation, which agents leave out as accanto leaves out its history), and
  writes to the agent's own Instructions and skills (TDD 8b). Applying or
  declining an offer joins the list in R2 (constitution 2.2).
- **Instructions and skills are written by the person.** They are text that later
  Turns follow. An agent that writes them, or a prompt injection that reaches one,
  would shape every later Turn, so in R1 only the person writes them. From R2 an
  agent's change to them is always an offer, in Ask first and Apply directly
  alike, as accanto keeps AGENT.md and skill writes pending (its `ALWAYS_PENDS`).
  Agents read both.
- **Credit stays with the actor.** An entry, check-in or outcome an agent creates
  has the agent as its source (constitution 1.4). Changing a row does not change
  its source: a person's entry the agent corrects still reads as the person's, and
  its audit row names the agent and its interface.
- **An agent writes what the person asks for.** Within a conversation, the
  built-in agent's instructions say to write only what the person asked for and to
  say anything else in its reply. The server cannot tell a requested write from an
  unrequested one inside a Turn, so this rule is in the instructions, not a
  check. Work with no person's Turn, such as R4's daily review, can only offer, and
  the server enforces that (constitution 2.1).

**Considered options**
- *Keep the R1 rule: record only, with everything else as an offer in R2:*
  rejected by the owner. R1 has no offers, so the agent could not help set up a
  season or fix a plan until R2.
- *Build Ask first in R1 for the writes outside recording:* rejected. It is R2's
  offers built early, without their consumers (D19).
- *Keep the rule that an agent changes only what it recorded:* rejected. The owner
  wants the agent to use the app as the person does, and the audit log already
  records who changed what. The owner can still reverse this.
- *An `IRREVERSIBLE` list of deletes that always wait, as accanto has:* not
  needed. Every agent-reachable delete in Koach is a soft delete or an end date,
  kept with its audit rows, and the one hard delete, Delete all my data, is on
  `PERSON_ONLY`.

**Consequences**
- The catalog grows to the size of the API: about 60 tools by the end of R1. A
  model sees every tool's schema on every Turn. If that costs too much or confuses
  the model, loading tools on demand is a later change to the catalog's
  registration, not to this rule.
- The PRD's tool table lists tool families, and the names follow the API
  operations. `record_entry` stays the name of the measurements tool.
- T11's and T12's agent-ownership checks, and T10's agent refusal on the profile,
  are removed (TDD T28). T13 and T16 build their tools to this rule.
- Constitution 4.1, PRD AGT-8, AGT-8a, AGT-13, AGT-20 and PLAT-5, CONTEXT.md's
  Agent and Agent mode, and TDD D5, D6, D18 and D20 are revised (TDD D22).
- Estimate marks are unchanged: an agent's write never clears one (constitution
  1.5, D10), even when it writes a value the person states. The person clears a
  mark with Edit.
- External agents stay at `/mcp` with API keys, and `/api` stays browser-only
  (D15). Parity comes through the shared catalog, not through accepting keys at
  `/api` as accanto does.
