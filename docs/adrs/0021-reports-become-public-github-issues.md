# Reports become public GitHub issues, with only the note, screen and route

**Status:** accepted (2026-12-06) · **Agreed with:** project owner, for filing
Reports to GitHub ([issue #34](https://github.com/mattjmcnaughton/koach/issues/34),
approved to build 2026-12-06). Proposed by the AI and awaiting the owner's yes:
keeping filing on `PERSON_ONLY`, and filing without an idempotency key.
**Builds on:** ADR 0008 · **Constitution:** 1.9, 3.4, 4.1, 5.4, 5.5, 8.2

The owner keeps finding bugs, ideas and wording fixes while using Koach and
wants to note each one from the screen it is on, as in accanto's
`features/bugReport/` and aleph's `report-bug.tsx`. Unlike them, Koach files
each one straight to GitHub, where the owner and his agents already work.
Koach's repository is public, so every report is public.

**Decision.**
- **A Report is one line, filed as an issue.** A button in the corner of every
  signed-in screen, and Ctrl/⌘ + ., open a sheet with one field of up to 280
  characters. `POST /api/reports` files it in `mattjmcnaughton/koach`
  (`GITHUB_REPORT_REPOSITORY`) and answers with the issue's number and URL.
  Koach stores nothing: the issue is the record.
- **Only the note, the screen and the route leave Koach.** The screen is the
  screen's name from a fixed list in the frontend, such as "You › Reminders";
  the route is the matched route's template, such as `/week/log`, never the URL
  or its query. The API checks both against fixed patterns (no digits, no IDs)
  and refuses any other field. No User ID, email, build, device, recent calls
  or page content is sent. The issue is opened by the token's owner, so it does
  not name who filed it. The sheet says this, and that the issue is public.
- **GitHub renders the note as typed.** The body puts the note in a code fence
  longer than any run of backticks in it, so an @mention notifies no one and
  `#12` links nowhere.
- **The token stays on the server.** `GITHUB_REPORT_TOKEN` is a Box secret
  (constitution 5.5): a fine-grained token limited to this repository with
  Issues read and write, and nothing else. Without it the route answers
  `503 reports_not_set_up`; a GitHub failure is `502 report_not_filed`, and the
  sheet keeps the note (1.9). Logs record the status and timing, never the note.
- **Only the person files a Report (`PERSON_ONLY`).** An agent that could file a
  public issue could copy health data from the conversation into it, and a
  prompt injection could make it do so. The route refuses API keys and the
  service refuses any actor but the person in the browser.
- **No idempotency key.** A retried filing makes a second issue. Nothing in
  Koach changes, the sheet sends once and disables itself while sending, and a
  duplicate costs the owner one closed issue, so a client-chosen ID and a table
  to remember it are not worth their weight (7.5). This is the one write that
  is not repeat-safe under 3.4.

**Considered options**
- *Store reports in Koach, as accanto and aleph do:* rejected by the owner's
  issue. The owner triages in GitHub, and a second inbox would need a list,
  statuses and its own retention.
- *Attach a screenshot, recent API calls or the build:* rejected. A screenshot
  shows health data, and the rest is more than the owner asked for in a public
  place. Accanto's TDD 21 rejected filing to GitHub for the same reason; here
  the note is the only free text, and the sheet warns before it is sent.
- *An agent tool to file reports:* rejected for now (above). The owner can
  reverse this; the tool would be a catalog line, and every report an agent
  files would still be public.

**Consequences**
- GitHub joins the named processors (constitution 5.4) for a Report's note,
  screen and route only; You › Where your data goes lists it.
- The operator creates the token and stores it as the `GITHUB_REPORT_TOKEN` Box
  secret ([box-operations](../technical/box-operations.md)); until then Report
  says it is not set up.
- A person can still type health details into a note. The sheet tells them not
  to; Koach cannot tell.
