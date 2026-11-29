# Koach is the OAuth authorization server for its MCP server

**Status:** default (recommendation), awaiting Matt: proposed by the AI 2026-11-29 and adopted as the default R3 builds to while the owner is away; the owner may veto it. Built in T57 (2026-11-29, branch `t57-oauth`, not yet merged) · **Builds on:**
ADR 0001, ADR 0005, ADR 0008, D15
**Applies to:** R3 onward · **Constitution:** 1.4, 3.4, 5.1, 5.2, 5.4, 8.2 · **PRD:** ACC-2, PLAT-4, PLAT-6, PRIV-5 · **TDD:** [R3](../technical/tdd-r3.md) 5, D34 to D36

From R1, external agents reach Koach's MCP server with API keys, which CLI agents
such as Claude Code can hold. Hosted apps such as claude.ai and the Claude iPhone
app cannot: they are given a URL and expect to sign in through OAuth. The
constitution (5.2) already says hosted MCP access uses OAuth; this records how.
Aleph, another of the owner's apps, runs the same flow in production for Claude
and Amp.

**Decision.**
- **Koach is its own authorization server,** following the MCP authorization
  specification (2025-11-25) and OAuth 2.1 for public clients, as aleph does:
  protected resource and authorization server metadata, PKCE with S256 only, no
  client secrets, one scope `mcp`.
- **Clients identify themselves with Client ID Metadata Documents.** The client
  ID is an HTTPS URL that Koach fetches for each request, to public addresses only,
  pinned to the checked address, without redirects, capped in size and time.
  There is no dynamic client registration.
- **The person consents in a signed-in browser.** A request waits in a table,
  bound to the browser that started it, and is answered once on Koach's consent
  page through person-only routes. Sign-in may return only to that page.
- **A connection is an API key row.** The code creates a row in `api_keys` with
  the client's ID and host; its access token is the row's `key_hash`. It acts as
  an external agent exactly as a key does, and is revoked the same way, at once.
  Tokens and codes are stored only as digests.
- **Tokens work only at `/mcp`.** Access tokens last an hour; refresh tokens rotate,
  last 90 days from last use, and revoke the connection when replayed, as does a
  replayed code.

**Considered options**
- *Delegate to Koach's sign-in provider as the authorization server:* rejected. Its
  tokens would be accepted at `/mcp` and could be replayed against anything else
  that trusts the provider (the specification's token passthrough), and the
  provider does not know Koach's allowlist, agent mode or connection names.
- *Dynamic client registration:* rejected for now. Claude, Claude Code and Amp use
  metadata documents, registration stores a row per client that anyone can create,
  and the next revision of the specification deprecates it.
- *A separate table for connections:* rejected. The actor, the name on entries,
  the audit log, listing and revoking are all the key's already.
- *Keeping the request in a signed cookie, as aleph's session does:* rejected
  because Koach's sign-ins are server-side rows with no signed session store; a
  table with a browser binding gives the same guarantee.

**Consequences**
- Koach serves protocol routes outside `/api` (`/.well-known/…`, `/oauth/authorize`,
  `/oauth/token`), which are not API operations and have no tools; the consent
  routes join `PERSON_ONLY`.
- `api_keys` gains nullable connection columns, and `sign_in_starts` a
  `return_to`.
- Koach makes outbound requests to client-chosen URLs, so the metadata fetcher's
  address checks are a security boundary with their own tests.
- A connection is a processor of what it reads (constitution 5.4); the consent
  page says so before Connect (PRIV-5).
