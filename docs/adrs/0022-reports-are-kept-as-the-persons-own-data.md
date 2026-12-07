# Reports are kept as the person's own data in Koach

**Status:** accepted (2026-12-07) · **Agreed with:** project owner, who reversed
ADR 0021 on 2026-12-07: reports stay in Koach's database, as in accanto and
aleph. Proposed by the AI and awaiting the owner's yes: listing reports is
person-only too, so no agent reads them yet (see Open question).
**Supersedes:** ADR 0021 · **Builds on:** ADR 0005, ADR 0008 ·
**Constitution:** 1.9, 3.4, 4.1, 5.1, 5.4, 6.3, 8.2

The owner keeps finding bugs, ideas and wording fixes while using Koach and
wants to note each one from the screen it is on (issue #34). ADR 0021 filed
each one as a public GitHub issue. It was never deployed. Accanto
(`services/bug_reports.py`, TDD 21: "Reports stay in Accanto's database.
Nothing is sent to GitHub or any other service") and aleph
(`repositories/bug_reports.py`) keep reports in their own table, each scoped
to the User who filed it, and Koach now does the same.

**Decision.**
- **A Report is one line, kept in `reports`.** A button in the corner of every
  signed-in screen, and Ctrl/⌘ + ., open a sheet with one field of up to 280
  characters. `POST /api/reports` keeps the note with the screen's name, such
  as "You › Reminders", and the matched route's template, such as `/week/log`,
  never the URL. The API checks both against fixed patterns (no digits, no
  IDs) and refuses any other field. Nothing leaves Koach, so no processor is
  added (5.4), and logs never hold the note (8.2).
- **It is the reporting User's data (5.1).** `reports` is a User-data table
  (`create_user_table`): scoped to the User, audited, and removed by Delete all
  my data. `GET /api/reports` lists only the caller's own, newest first, in
  You › Reports. No one else, and no admin, reads them.
- **Repeat-safe (3.4).** Filing takes a client-chosen ID; the sheet keeps one
  per opening, so Save again after a failure returns the original. A filed
  report is never changed: koach_app may only insert and read `reports`.
- **Person-only (`PERSON_ONLY`).** Filing and listing need the person in the
  browser, as accanto's and aleph's bug reports do. Reports are notes about the
  app, not the person's health, and the agent has no reason to file one.

**Considered options**
- *File to GitHub (ADR 0021):* reversed by the owner.
- *An operator command that prints every User's reports:* rejected. It would
  let the operator read other Users' data, which 5.1's "no admins" forbids.
- *Accanto's kinds (bug, idea, fix), statuses and diagnostics:* left out. The
  issue asks for one line with the screen and route; each is a later change.

**Consequences**
- The owner reads his own reports in You › Reports, on any device he is signed
  in on. Reports other Users file are theirs alone; he never sees them.
- `GITHUB_REPORT_TOKEN` and the GitHub processor from ADR 0021 are gone.
- Migration 0040 creates `reports`; `SCHEMA_REVISION` is 0040, so the code
  waits for the migration before it serves.

**Open question.** For a coding agent to work from reports, it needs to read
them. Within 5.1 the way is the owner's own credential: put `GET /api/reports`
in the catalog as a `read_reports` tool, so an agent he connects over MCP with
his API key reads his reports and no one else's. That takes it off
`PERSON_ONLY`, and the code thread would hold a production key. Until the owner
chooses, he copies a report into the thread himself.
