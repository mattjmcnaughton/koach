# Reminders go over Web Push, from a 5-minute in-process tick

**Status:** accepted (2026-12-02), with the core refactor plan Matt approved · **Builds on:** ADR 0008, ADR 0014
**Applies to:** T79 onward · **Constitution:** 1.1, 3.4, 5.4, 7.5, 8.2 · **Plan:** core refactor 1.7 and 4.4, T79

Matt asked to be reminded at a time he sets if a planned workout isn't done,
and at another if food or habits aren't recorded, on his iPhone, where Koach
is a Home Screen app. Aleph already sends Web Push to a Home Screen app.

**Decision.**
- **Web Push, ported from Aleph** (`push_keys.py`, `push_endpoint.py`,
  `services/push.py`): a hand-written sender over `httpx`, VAPID ES256 and RFC
  8291 `aes128gcm`, tested against the RFC's Appendix A vector. One try, no
  redirects; 404 or 410 deletes the Device; endpoints only on Apple's, Google's,
  Mozilla's and Microsoft's push hosts. No key means no sender.
- **The payload is encrypted end to end**, so it may name what's open
  ("protein not recorded"). Endpoints, keys and payloads never reach a log,
  span or the audit log: `push_devices` has no audit trigger, like a Sign-in's
  token.
- **A tick every 5 minutes in each process** (ADR 0014's in-process job, the
  first built). For each reminder whose time has passed, at most 2 hours ago,
  it inserts into `reminder_sends (user_id, kind, local_date)` with `on
  conflict do nothing` and sends only if it won: once a day per kind, across
  ticks and machines. Later than 2 hours is dropped, not sent late.
- **What is missing is read at send time** from the plan and the log, with
  sessions in progress not counted as done, and never on an off day.
- **The tick holds the schedule in memory** and reads the database only when a
  reminder falls due, so Neon's compute can suspend between reminders. The
  schedule is read again when this process changes a time, a Device, a time
  zone or deletes a User; a read that overlaps a change isn't kept. A claim
  that fails (a User deleted on another machine, a dropped connection) is
  retried next tick and never stops the others.
- **At most 10 Devices per person**, the least recently seen forgotten, so one
  account can't make the tick fan out without bound. An endpoint moves to
  another person only with the same keys.
- **Settings are the person's** (`PERSON_ONLY`): no agent sets the times or
  registers a Device.

**Considered options**
- *A Web Push library (`pywebpush`):* rejected, as in Aleph: it pulls in
  `py-vapid` and `http-ece` for what is 100 lines over `cryptography` and
  `joserfc`, which Koach already has.
- *Querying every 5 minutes:* rejected. It keeps Neon awake all day for two
  sends.
- *Sending late after a deploy or pause:* rejected. "Upper A is still on
  today's plan" at 11 pm is noise.
- *An external scheduler:* rejected, as in ADR 0014.

**Consequences**
- A time changed on another machine reaches this one's schedule at its next
  start. Koach runs one process today; the claim keeps a send single if that
  changes.
- Real delivery to an iPhone can't run in CI; Matt checks one after deploy.
- iOS can drop a subscription silently, so the app registers its Device again
  on every launch and return to the front.
