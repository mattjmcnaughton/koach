# Stream agent replies with server-sent events and save every Turn

**Status:** accepted (2026-10-23), amended 2026-11-29 · **Agreed with:** project owner
**Applies to:** R1 onward · **Constitution:** 1.9, 3.4, 4.2 · **PRD:** AGT-2, AGT-3, NFR-2, NFR-3, UI-9

A Tell Koach request takes seconds: the targets are 5 for text and 10 for a photo. The
agent reads data, records entries and may ask a clarifying question along the way.
The person should see that work as it happens, and a dropped connection on a phone
must not lose anything.

The person's Turn is sent as one `POST` to the conversation. The response is a stream
of server-sent events. There is a quiet line for each tool call as it happens, then
the reply text in pieces, then exactly one terminal event: `done` with the saved
Turn's ID, or `error`. The client reads the stream with `fetch` and a stream reader,
because `EventSource` cannot `POST`.

**The reply outlives the request (amended 2026-11-29).** The reply runs in a task
of its own on the server, and the stream only follows it. When the phone drops
the connection, as a Home Screen app does when it is backgrounded or changes
network, the reply keeps running, saves its text and tool calls, and the
conversation shows it on reload. Ending the stream never cancels the reply; only
the whole-reply timeout and shutdown do, and both save it as failed. This is
the owner's decision after accanto's "Load failed" bug, where a reply tied to the
request died with it and was lost. The number of replies running at once is
capped for the whole Box, and past the cap a Turn is refused before streaming.

Every Turn, and every tool call within it, is saved as it happens. Entries the agent
records are committed by their own service operations, with the agent as source. If
the stream drops, the phone reloads the conversation and shows what was saved. The
person's Turn carries a client-chosen ID, so resending it after a drop returns the
existing Turn instead of running the agent twice (constitution 3.4).

The implementation follows aleph's tutor stream:
- every refusal that can still be an ordinary error is returned before the stream
  starts, such as one reply already in flight for this User;
- a heartbeat comment is sent every 15 seconds;
- the database session is released before streaming;
- a whole-reply timeout applies, after which the reply is saved as failed;
- a dropped connection ends only the stream, never the reply;
- headers stop proxies from buffering the stream.

**Considered options**
- *One `POST` returning the finished Turn:* rejected. It shows a spinner for 5 to 10
  seconds, and a drop near the end gives no feedback.
- *Start, then poll:* rejected. It is choppier on screen and adds polling for no gain
  once Turns are saved.
- *WebSockets:* rejected. They are two-way and long-lived, which a request and its
  reply do not need.

**Consequences**
- One reply at a time per User. A second request while one runs is refused with a
  conflict, before streaming. Resending a person's Turn after a drop returns the
  saved reply once it is done, or a conflict while it still runs.
- A reply running when the process stops is saved as failed by shutdown. The
  server waits for open streams before shutting down, so a reply whose phone is
  still connected usually finishes and is saved as done; a graceful-shutdown
  timeout bounds that wait. A reply left running by a hard crash reads as failed
  once past the whole-reply timeout.
- The tool-call lines double as AGT-2's record. Each links to what the tool read,
  recorded or asked.
- A clarifying question ends the Turn. The person's answer is the next Turn, and the
  agent continues the original request from the saved conversation.
- What the person typed stays on screen until `done` arrives (NFR-3).
- External agents in R3 call tools through MCP, not this stream. Their calls are saved
  as Turns marked with the agent's name.
