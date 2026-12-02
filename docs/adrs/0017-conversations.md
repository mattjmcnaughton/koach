# Several conversations, each the agent's whole memory of itself

**Status:** accepted (2026-12-02), with the core refactor plan Matt approved · **Builds on:** ADR 0004, ADR 0009, ADR 0010, ADR 0012
**Applies to:** T81 onward · **Constitution:** 2.1, 3.4, 4.1, 5.3, 8.2 · **Plan:** core refactor 1.5, 4.2, T81

One endless conversation mixed meals, workouts and an outside agent's work, and
the agent's history held whatever came last. Matt wanted Accanto's chat: many
conversations, history one tap away, and a new chat when a new moment starts.

**Decision.**
- **A conversation** (`conversations`) has a title, who started it (`person`,
  `external_agent` or `suggestion_run`), `last_turn_at` (kept by a trigger in
  the Turn's own transaction), `seen_at` and `archived_at`. Every Turn has a
  `conversation_id`. Archiving hides one from the list; nothing is deleted
  except by Delete all my data.
- **The agent's history is one conversation's Turns.** Facts from other
  conversations reach it only through the log and its read tools.
- **The person's conversations** are made by their first message, under an ID
  the app chooses, and titled from its words, so empty chats never pile up.
  **Tell Koach resumes** the newest one the person started if its last Turn is
  under 2 hours old, else starts a new one; a purpose overrides the rule (an
  offer opens its conversation, "Tell Koach how it went" starts new, a reply on
  its way reopens its own).
- **Each external agent has one conversation**, named after its key or
  connection, with an ID derived from the agent's. Its hourly Turns and offer
  Turns go there. Only it writes there; revoking it leaves it readable.
- **Each suggestion run starts its own conversation**, titled with its offer.
  The person may reply there. Agents' and runs' conversations show a dot until
  opened.
- **The list's preview, open offers and dot are read on request**, never
  stored. An offer names its conversation, so a link opens there at its Turn;
  an **Open offers** filter gathers them from every conversation.
- **One reply at a time** stays a database rule; the app blocks switching chats
  while one streams. **Stop** saves the words streamed so far as the reply.
- **Up to 4 photos per Turn**, of anything, never stored (`photo_count`).
- **Voice is the keyboard's dictation key on iPhone**: no mic there, no audio
  recorded, no transcription endpoint. A desktop browser that can dictate shows
  a mic that types into the box.

**Migration.** 0035 is expand only: existing Turns move into one **Koach**
conversation, and each external agent's into its own. `photo_sent` is still
written beside `photo_count`, and a `BEFORE INSERT` trigger files Turns from the
release before T81 as the backfill did. T84 drops the trigger and `photo_sent`,
and makes `conversation_id` `NOT NULL`.

**Options considered.** Calendar-day chats (midnight splits an evening; breakfast
and dinner share one); always resume (chats grow for days); always new (a
follow-up loses its context). Recorded audio with server transcription (works on
iPhone, but stores nothing Matt needs and costs a call and an upload).

**Consequences.** `GET /api/conversation` is replaced by `GET /api/conversations`
and `GET/PATCH /api/conversations/{id}`; all are `PERSON_ONLY`. A model that
needs earlier context from another chat reads the log.
