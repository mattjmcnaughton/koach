# Koach constitution

Status: agreed 2026-10-19.

These are the product and engineering principles that every PRD, TDD, ADR, ticket
and review must satisfy. The product principles live in the
[product brief](product/brief.md); this document states what each means for the
system and adds the engineering principles of its own. They apply from the first
production code. The prototype is a reference for shape, not a target.

Terms come from [CONTEXT.md](../CONTEXT.md), including **User** and **audit
log**.

Each principle has a statement, its rationale, and how a reviewer checks it.

## 1. Honest record

**1.1 Unknown is absent, never zero.** A value that was not recorded is stored as
absent and is never defaulted to zero, in storage, DTOs, calculations or display.
A plan item without an outcome is unrecorded, never skipped.
_Why:_ a missing measurement or outcome read as zero or as a miss misrepresents
what happened.
_Check:_ recorded quantities are nullable end to end; tests show a period with no
matching entries reads as not recorded, and a plan item without an outcome is
not counted as skipped.

**1.2 Recording reality never rewrites the plan.** Entries and outcomes never
change what a plan item intended; an outcome is attached to a plan item, and
fulfilment is a link to an entry.
_Why:_ the plan is a helpful default and the log is what happened; merging them
loses both.
_Check:_ no code path that records an entry or outcome writes a plan item's
intended fields.

**1.3 Planned rest is stored explicitly.** Planned rest is its own stored
intention, distinct from a date with nothing planned.
_Why:_ choosing to rest is a decision; an empty day is not.
_Check:_ the model distinguishes planned rest from absence, and a test shows a
date with nothing planned does not read as rest.

**1.4 Every entry, check-in and outcome has exactly one source, set by the
server.** The source is derived from the credential and interface that made the
call, never from a value the caller supplies.
_Why:_ an external agent must not be able to claim to be the User.
_Check:_ write DTOs have no source field; tests show the same write through an
agent credential and a User credential stores different sources.

**1.5 Estimates stay marked until the User sets the value.** A value marked as an
estimate keeps the mark until the User enters that value themselves; an agent
re-estimating it does not clear it.
_Why:_ the User must always be able to tell what was known from what was
approximated.
_Check:_ tests cover User and agent edits of an estimated field.

**1.6 Derived values are derived, never entered.** Estimated one-rep max,
personal records, habit progress, goal status and calorie
calculations are computed from the log and profile. A calculated habit target is only ever suggested. A
training max is not derived: it is a value the User sets, always shown as theirs,
never as an estimate.
_Why:_ a derived value that can be typed in can disagree with the log it claims
to summarize.
_Check:_ no write path accepts a derived value; any stored copy can be rebuilt
from its inputs.

**1.7 History is preserved.** Each period is judged against the habit target
that applied then; renaming an exercise keeps its history; editing a workout
template never rewrites existing plan items.
_Why:_ looking back must show what was true at the time.
_Check:_ tests change a habit target, rename an exercise and edit a template,
then confirm earlier periods and plan items are unchanged.

**1.8 Recording asks for the least.** An entry needs only its kind, date and
source; every other field is optional.
_Why:_ recording must take seconds on a phone, and precision can come later from
the agent or a correction.
_Check:_ the minimal entry of each kind is accepted by the API and covered by a
test.

**1.9 Failures are explicit.** A failed load is never shown as an empty log or a
zero; a save is reported as successful only once it is durably stored; values
the User entered survive a failed save. Work that runs in the background, such as
the daily review or a photo estimate, reports waiting, done or failed, and is safe
to run twice.
_Why:_ a silent failure looks like an honest record and is not one.
_Check:_ the UI and API distinguish errors from empty results; tests cover a
failed save, an interrupted background run and a run repeated for the same day.

## 2. Offers and confirmation

**2.1 Nothing an agent originates takes effect until the User confirms it.**
Anything an agent starts on its own is offered in the conversation; Not now
changes nothing.
_Why:_ the User stays in charge of their own plans, targets and log.
_Check:_ agent-originated writes exist only as offers; tests show Not now leaves
all data unchanged.

**2.2 An offer applies whole or not at all, and only the User applies it.**
Applying an offer runs each of its writes through the ordinary service
operations in one transaction, checked again at that moment; if any is refused,
nothing is applied and the User sees why. Anything with a recorded outcome is
never part of an offer. No agent credential can apply an offer, and the agent
mode never lets one apply itself.
_Why:_ the User agreed to what the offer said, not to a partial or different
change.
_Check:_ tests apply an offer whose write has become invalid and confirm no
partial effect, and show an agent credential refused when it tries to apply one.

**2.3 There is no undo.** An applied offer, like any write, is corrected by hand
or by another offer. The conversation shows each offer as applied or not, and the
audit log keeps every write.
_Why:_ undo adds rules that have not yet earned their place.
_Check:_ no undo operation exists; tests read an applied offer's state from the
conversation.

## 3. One capability layer

**3.1 Every capability is a service operation shared by all interfaces.** The web
app, the API, the MCP server, the built-in agent and external agents all call the
same services; the web app uses the same documented API. Nothing is reachable
only from the UI or only from an agent; interfaces differ only in what a
credential may call (4.1).
_Why:_ anything one interface can do, the others can too, under the same rules.
_Check:_ no business logic in routers, MCP tools or frontend code; each new
capability has an API endpoint.

**3.2 Domain rules are enforced on the server.** Rules live in domain code and
services, never only in the frontend or in a prompt. Domain rules do not depend
on HTTP, the ORM or the model provider.
_Why:_ every interface, including an agent that ignores its instructions, must
meet the same rules.
_Check:_ domain rules have unit tests that need no database, HTTP or model.

**3.3 Agent tools map to capabilities one to one.** Each tool used by Koach's
own agent and each MCP tool is one service capability, also documented in the
API.
_Why:_ the conversation can show exactly which capability was used, and
external agents get the same tools as the built-in agent.
_Check:_ the tool list and the API reference agree.

**3.4 Retries are safe, and concurrent rules hold.** Every write is safe to
repeat: a create carries a client-chosen ID, and repeating it returns the
original; reusing that ID with different input is a conflict; setting an
outcome, a day total or a check-in answer again sets the same value; deleting
again changes nothing. When two writes edit the same thing, the later one wins,
and the audit log keeps both. Rules that must hold under concurrent writes, such
as one day total per day or an offer applied once, are enforced by database
constraints, not by checks in code or in-process locks.
_Why:_ the phone, the built-in agent and external agents retry, and two machines run
at once during a deploy.
_Check:_ tests cover a retried write of each kind, and two concurrent writes that
would break a rule.

## 4. Agents

**4.1 Agents can do what the API does, at the User's request and as the agent
mode allows.** Every API operation is an agent tool, except the person-only
operations: the agent mode, API keys, the model key, signing in and out, Delete
all my data, access requests, the conversation's own routes, writing the agent's
Instructions and skills, and applying or declining an offer. At the User's
request an agent may record, change or delete anything else, whoever recorded
it, including plans, habit targets, the season, goals, systems, habits, usual
meals and the profile's units and time zone (a request to record a training
session still covers marking done the planned workout it fulfils that day).
Anything the agent originates is an offer (2.1). The agent mode decides the
rest: in Apply directly a requested write runs at once, in Ask first every
agent write is an offer, and in Read only every agent write is refused.
_Why:_ the User can do everything through an agent that they can do by hand, as
in accanto, while the settings that govern agents, and the text they follow,
stay the User's alone.
_Check:_ a test fails when an API operation has neither a tool nor a place on
the person-only list; each person-only operation refuses every agent credential;
each agent write is tested in each mode.

**4.2 Tool calls are visible in the conversation.** Every tool call appears in the
conversation, linked to what it read, recorded or offered.
_Why:_ the User can see what the agent looked at and what it did.
_Check:_ each entry and offer made by an agent links to its point in the
conversation.

**4.3 Agent output is validated like any other input.** Agent writes go through
the same DTOs and domain rules as any client. Text the agent reads, such as notes
and meal descriptions, is data, not instructions. Model output and free text are
rendered without raw HTML or dangerous link types, through one shared component.
_Why:_ a model can be wrong or be misled.
_Check:_ no internal path lets an agent write around the service layer; no other
component renders model output or free text.

**4.4 Models are reached through one seam.** Agents bind no model; the model for
each role is set in configuration from an allowlist and reached through one
OpenRouter service. Tests use a deterministic stub model that production refuses
to start with. Tests against live models are opt-in and marked `external`.
_Why:_ the model can change without touching agents, and the default test suite
never spends money or depends on a provider.
_Check:_ only the model service imports the provider; configuration rejects the
stub in production.

## 5. Privacy and security

**5.1 Each User owns their own data.** Koach admits several Users, each private
to themselves: all personal data is scoped to its User, and no User can read or
change another's. Only people on the sign-up allowlist can become Users, and
there are no admins. Authorization is checked against the current User on every
request, including retries.
_Why:_ Koach is a private app for each person who uses it, and every credential
needs a clear owner.
_Check:_ repository queries filter by User; tests show another User's
identifiers are refused and an address not on the allowlist cannot sign up.

**5.2 Every interface is authenticated before personal health data is stored.**
Each Sign-in in a browser is individually revocable; direct API access uses
individually revocable API keys, shown once and stored only as hashes; hosted MCP
access uses OAuth. A credential loses access as soon as it is revoked, its User is
deleted, or its User is removed from the sign-up allowlist. Production refuses to start with
development secrets. The sign-in provider and browser flows belong in the TDD.
_Why:_ health data is sensitive, and every client and external agent must be
identifiable and revocable on its own.
_Check:_ no unauthenticated route returns or accepts personal data; tests cover
revoked keys and production configuration.

**5.3 Personal health data stays server-side.** The browser holds no durable copy
beyond what the current session needs.
_Why:_ the server is the one place that is authenticated, backed up and
deletable.
_Check:_ no personal data in browser storage beyond the session.

**5.4 Personal health data goes only to named processors.** These are the
hosting provider (Amp, whose Box runs Koach), the database provider (Neon), OpenRouter and the model
providers it routes to, Logfire, and agents the User connects, which receive
only what their granted tools return. There are no third-party analytics. Any
other recipient needs an ADR and the project owner's agreement.
_Why:_ every copy of health data is a risk, so each one is a deliberate choice.
_Check:_ new outbound integrations are listed here or in an ADR.

**5.5 Secrets live only in the environment.** Secrets come from environment
variables and the Box deployment's secrets, never from the repository, logs, fixtures or the
conversation.
_Why:_ a leaked secret exposes all of the User's data.
_Check:_ configuration reads secrets from the environment; secret scanning is
clean.

**5.6 Examples are synthetic.** Fixtures, docs, evals, commits, screenshots and
demos use deliberately synthetic data, never the User's real health data.
_Why:_ the repository and its history are not private storage.
_Check:_ reviewers confirm the provenance of example data.

## 6. Data and time

**6.1 Dates are local calendar dates.** Entries and plan items carry a local date
and an optional local time. "Today" and period boundaries come from the profile's
time zone; changing it never moves existing entries. System timestamps are UTC.
_Why:_ a meal eaten at 11 pm belongs to that day wherever the server runs.
_Check:_ tests cover period boundaries near midnight and a time zone change.

**6.2 Units are stored in metric, exactly.** Quantities are stored in metric units
as exact decimals, converted with exactly defined factors, and shown in the
units the User selects in their profile. Rounding happens only for display.
_Why:_ one stored unit keeps calculations simple, and exact factors make imperial
input round-trip unchanged.
_Check:_ tests round-trip imperial values; no floating-point storage of
quantities.

**6.3 Deletion is soft; deleting the User removes everything.** A deleted item is
excluded from every view, calculation and agent read but stays stored. Deleting
the User permanently removes the User and all their data, including the audit
log. No backups are kept; the only other copy is the database provider's own
restore history, which expires within its stated window.
_Why:_ ordinary deletes stay recoverable, and the User can still erase everything.
_Check:_ tests show deleted items absent from reads and totals; User deletion is
covered end to end.

**6.4 Every saved write is in the audit log.** Each write is appended to the
audit log with before and after, source, interface and time, in the same
transaction as the write. Ordinary operations cannot rewrite or remove what the
audit log holds. The audit log is internal, is not shown in the app, and never counts
toward a habit.
_Why:_ agents write directly, so any write must be possible to inspect and
recover.
_Check:_ tests show a write and its audit log addition succeed or fail together.

**6.5 Migrations are forward-only and safe.** There are no downgrade migrations.
Each migration works with the release already running (expand, then contract in
a later release). No migration discards data the User entered without an
explicit, agreed step. Migrations are tested against
synthetic data only.
_Why:_ the way back is fixing forward, since there are no backups, and deploys must not
break the running release.
_Check:_ reviewers confirm a migration is additive or that its contract step
follows an earlier release.

## 7. Engineering

**7.1 Keep the layering.** Routers call services, services call repositories;
DTOs are always separate from database models. Domain code and agent definitions
import nothing above them: no services, repositories, database, configuration,
HTTP framework or model provider.
_Why:_ each layer can change and be tested on its own, and the same agent runs
against the stub model in tests.
_Check:_ no router reaches a repository or returns a model; an automated import
check fails the build when domain code or an agent definition imports a layer
above it.

**7.2 Test at the lowest level that gives confidence.** Unit tests for domain
rules and calculations, integration tests where correctness depends on components
together, end-to-end tests where it depends on the UI. Prefer small fakes to
mocks of internal collaborators. Every rule in sections 1, 2 and 4.1 has tests
whose expected values are worked out independently, not copied from the
implementation. Test-first is the default, not a requirement.
_Why:_ these rules are the product's promises, and a test that repeats the
formula proves nothing.
_Check:_ each rule a change touches names its tests.

**7.3 TDDs list the domain rules they touch.** Each TDD names the rules it
affects, their source in `CONTEXT.md` or this document, the operations that
enforce them, and worked examples that verify them. Unresolved behavior is marked
as unresolved, not decided in code.
_Why:_ domain decisions are made deliberately, with the project owner.
_Check:_ every TDD has this list, or says why it has no domain impact.

**7.4 Check locally; CI is the merge gate.** Run `just gate` before pushing, and
other checks the change calls for. Required CI checks must pass before merging.
_Why:_ local checks catch problems early; CI is the shared standard.
_Check:_ CI is green on the merged commit.

**7.5 Add complexity only for a concrete need.** Prefer the existing stack. Add
dependencies with a brief rationale; agree new services, running costs and large
architectural commitments with the project owner first.
_Why:_ a private app for a few Users cannot afford infrastructure it does not
use.
_Check:_ new services and dependencies have a stated reason.

**7.6 Record significant decisions as ADRs.** A significant decision that outlives
a single TDD is recorded as a short ADR in `docs/adrs/`, with status and date,
the decision, options considered and consequences, and agreed with the project
owner.
_Why:_ decisions are easy to forget and expensive to reverse unknowingly.
_Check:_ reviewers ask whether a change makes such a decision.

## 8. Operability

**8.1 Health probes stay accurate.** `/healthz` reports the process is alive;
`/readyz` reports whether the service, including its database, can serve.
_Why:_ every release is checked against them before it counts as deployed, and
anything watching Koach reads them.
_Check:_ readiness tests cover an unavailable database.

**8.2 Logs carry no personal health data.** Logs and telemetry are structured and
contain identifiers, operation names, timings and error codes, never personal
health data, free text or secrets. Model traces in Logfire are no exception: they
record the model, timings, token counts and tool names, never conversation text
(the person's words, the agent's replies, instructions, tool arguments or
results) and never images; a trace records only that a photo was sent.
_Why:_ diagnostics should not become a second copy of the User's health data.
_Check:_ reviewers check new log fields and span attributes.

## Governance

When proposed work conflicts with these principles, raise and resolve the conflict
explicitly. Discuss a change to a principle's meaning with the project owner
before amending it, and record it below with a short rationale. Clarifications
that keep the meaning can be made directly.

- This document owns the shared principles.
- [CONTEXT.md](../CONTEXT.md) owns domain meanings.
- The [product brief](product/brief.md) and the PRD own product direction and
  scope.
- TDDs own concrete design; ADRs own significant decisions that outlive them.
- [Architecture](architecture.md) and [development](development.md) own
  implementation conventions, tools and commands.

### Amendment notes

- 2026-10-19: First version.
- 2026-10-21: 2.3 undo also reverts off days, so a change that cleared plans for
  an off day is undone whole. 4.1 lets an agent replace a day's total, such as
  steps, with a value the User states; the User has said the number, Undo
  restores the old one, and the audit log keeps both.
- 2026-10-23: 2.3 settles a change when a pause it started ends, as well as when a
  plan item it touched gets an outcome. 3.4 requires database constraints for rules
  that must hold under concurrent writes. 4.3 covers how model output and free text
  are rendered. 7.1 adds automated import boundaries for domain code and agent
  definitions. 8.2 keeps images out of model traces, so meal photos are never
  stored. Clarifications without a change of meaning: 1.9 covers background work,
  4.1 states that recording a training session covers the planned workout it
  fulfils, and 5.1 and 7.5 say "a single User" instead of "single-owner".
- 2026-10-23 (later): 8.3 removed: Koach keeps no backups; the database provider's
  restore history is the only other copy. 6.3 and 6.5 no longer mention backups.
- 2026-10-23 (later): 5.4 names Neon as the database provider instead of Fly.io's
  Postgres, recorded in an ADR.
- 2026-10-23 (later): 3.4 drops stale-write rejection: writes are safe to repeat,
  the later of two edits wins, and the audit log keeps both.
- 2026-10-24: Koach admits several Users, each private to themselves, from a
  sign-up allowlist with no admins (5.1, 5.2, 7.5). Undo is removed: 2.3 keeps the
  change history without undo, and 4.1 lets an agent delete, rather than undo,
  entries it recorded. 1.6 says a training max is set by the User, not derived.
  5.2 names Sign-ins as individually revocable.
- 2026-11-27: Clarification without a change of meaning: Koach's own agent is
  called the **built-in agent**, and an agent the User connects is an **external
  agent**.
- 2026-11-28: Clarification without a change of meaning: a practice is now called a
  **habit**, and a **system** sits between a goal and its habits (`CONTEXT.md`).
- 2026-11-28 (later): Clarification without a change of meaning: 1.6 names a goal
  status read from the log among derived values, so it can't be set by hand; a
  goal the User answers is their own account, like a check-in (`CONTEXT.md`).
- 2026-11-28 (later): Proposals are replaced by offers in the conversation. 2.1 and
  2.2 speak of offers, which apply whole or not at all, checked again when the User
  applies them, instead of against a stored preview; only the User applies one. 2.3
  drops the change history: the conversation shows each offer as applied or not, and
  the audit log keeps every write. 4.1 adds the agent mode (Read only, Ask first,
  Apply directly), which can only narrow what agents write directly, and lets an
  agent record a goal value the User states. 1.6: every goal is quantifiable, so a
  goal's status is always derived, from the log or from goal values; goal answers
  are gone.
- 2026-11-28 (later): Koach runs on an Amp Box instead of Fly.io, by the owner's
  decision (ADR 0002, `docs/technical/box-operations.md`). 5.4 names Amp as the
  hosting provider, 5.5 names the Box's secrets, and 8.1's reason no longer names
  Fly. The principles keep their meaning.
- 2026-11-28 (later): By the owner's decision, 8.2 keeps conversation text out of
  model traces, as accanto does. It had allowed traces to contain it.
- 2026-11-29: By the owner's decision, following accanto, 4.1 lets agents do
  anything the API does, as the agent mode allows, instead of only recording
  (ADR 0008). Changes to plans, targets, the season and the profile no longer
  wait for offers in Apply directly. Agents may change what the User recorded;
  this reading of the owner's decision awaits the owner's confirmation. The
  person-only operations, including Instructions and skills, are listed in 4.1.
  Anything an agent originates is still an offer (2.1).
