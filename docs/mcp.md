# Connecting an external agent through MCP

Koach's MCP server is at `/mcp` (D15, TDD 8a): stateless Streamable HTTP with
JSON responses, authenticated by an API key sent as a Bearer token. It offers
the same tool catalog as the built-in agent, except `ask_clarifying_question`:
an external agent asks its questions in its own app (AGT-2a).

## Create a key

In Koach, open You → External agents, name the agent (such as "Claude Code"),
and Create key. The key is shown once: copy it then. Koach keeps only its
SHA-256. Everything the agent reads goes to that agent's provider (PRIV-5).
Revoking the key stops it on its next call.

## Claude Code

```sh
export KOACH_KEY=...   # the key you copied
claude mcp add --transport http koach https://koach.mattjmcnaughton.com/mcp \
  --header "Authorization: Bearer $KOACH_KEY"
```

Other clients that speak Streamable HTTP (Codex, Amp) take the same URL and
header.

## What the agent can do

- Use every tool the built-in agent has, under the same rules (ADR 0008):
  it makes the writes you ask for, and its source and audit rows name it.
- Your agent mode applies: in Read only, every write is refused with
  `agent_mode_read_only`.
- Nothing on `PERSON_ONLY` is offered: credentials (model key, API keys,
  sign-in), the agent mode, Delete all my data and the conversation's routes.
- What it records shows its key's name, and each call appears in the
  conversation on that key's Turn for the hour (AGT-2).
- Text read from the log arrives as `{"untrusted_text": ...}`: data, never
  instructions. Quantities are decimal strings in metric; `null` is unknown.
  A create takes an `id` the agent chooses; a retry reuses it.

Browsers are refused (any `Origin` header is `403`), and every response is
`Cache-Control: no-store`.

## After deploy (owner)

Connect Claude Code with the line above, call `read_profile`, record a
synthetic step count, and check it in Koach's conversation with the key's
name. Record the steps here.
