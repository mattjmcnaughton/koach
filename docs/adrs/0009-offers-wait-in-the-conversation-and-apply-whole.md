# Offers wait in the conversation and apply whole, only by the person

**Status:** default (recommendation), awaiting Matt: proposed by the AI 2026-11-29 and adopted by the Space as the default R2 builds to; the owner may veto it; built in T40 (2026-11-29) · **Builds on:**
D19, D20, ADR 0005, ADR 0008
**Applies to:** R2 onward · **Constitution:** 1.4, 1.5, 2.1 to 2.3, 3.4, 4.1 to 4.3 · **PRD:** PROP-3 to PROP-6, PROP-8, AGT-1, AGT-13, AGT-20, AGT-22 to AGT-24 · **TDD:** [R2](../technical/tdd-r2.md) 6, D23 to D25, D31

From R2 an agent's write can wait for the person: everything an agent starts on
its own, every agent write in Ask first, and every agent change to Instructions
and skills. The PRD settles what the person sees (one card, or a summary card
with one Apply, applied whole or not at all, checked again when applied). This
records how Koach stores, drafts and applies an offer, following accanto's
pending changes where they fit.

**Decision.**
- **Stored as tool calls not yet run.** An offer is one row per agent Turn with
  its writes, each the catalog tool's name and its validated input, with the IDs
  it would create fixed when drafted. There is no stored preview and no change
  history.
- **One gate.** The catalog's write wrapper, in the write's transaction after
  reading the agent mode, runs, drafts or refuses. It drafts every write in Ask
  first, every write in a suggestion run (ADR 0010), `offer_changes` in any mode
  but Read only, and the tools on `ALWAYS_OFFERS` (Instructions and skills, as
  accanto's `ALWAYS_PENDS`) in Ask first and Apply directly alike. Read only
  refuses all of them.
- **Checked when drafted.** A draft is refused if it touches a plan item with an
  outcome, or if it fails a dry run: it and the offer's earlier writes run in a
  rolled-back savepoint, as accanto validates a draft before storing it.
- **Lines are the server's.** Each write tool has a function that writes its line
  in the person's terms from its input. The model gives the title only. A model
  that is wrong or misled cannot describe one change as another.
- **Applied whole, once, only by the person.** Apply is browser only and on
  `PERSON_ONLY`. A conditional update from open to applied makes a second Apply a
  no-op. Every write then runs through its catalog tool in one transaction, as the
  offering agent with the offer's ID on the actor, so sources and estimate marks
  stay the agent's and the audit log ties the writes to the person's apply. Any
  refusal rolls everything back; the offer is then marked refused with the line
  that failed.

**Considered options**
- *Accanto's Apply all, each change in its own transaction, stopping at the first
  failure:* rejected. The PRD and constitution 2.2 require all or nothing.
- *A stored preview the person applies as shown:* rejected with proposals (D19).
  The writes are checked against the data when applied instead.
- *Lines written by the model:* rejected. They would make the card the model's
  account of the change rather than the server's.
- *Applying as the person, so applied writes read as the person's:* rejected. The
  agent drafted them; constitution 1.4 keeps that credit, and an applied estimate
  stays marked (1.5).

**Consequences**
- Every write tool needs a line function, checked by `test_catalog.py`.
- `POST /api/offers` (`offer_changes`) is the one operation only agents call
  (`AGENT_ONLY`), the mirror of `PERSON_ONLY`.
- The Instructions and skill writes leave `PERSON_ONLY` and become tools that are
  always drafted; their services accept an agent actor only while an offer is
  applied.
- A dry run repeats the offer's earlier writes, so an offer is capped at 50 writes.
- R3's offers over MCP and R5's pause reuse this path.
