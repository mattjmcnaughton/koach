# TDD: R3 Hosted external agents

Status: ready to build as defaults, 2026-11-29. Written by the AI so R3 can
start building as R2 lands. The owner is away and has authorized overnight work
through R4, so every open product question (Q1 to Q13) and every decision (D34
to D40, ADRs 0011 and 0012) takes the AI's recommendation as a **default
(recommendation), awaiting Matt**: builders build to it, and the owner can veto
any of them. The body states each default where it applies, marked "(Qn default,
awaiting Matt)". A veto changes this document first, then the tickets it names
(constitution 7.3). Section 12 is the ticket list.

Builds on the [PRD](../product/prd.md) (the R3 row in section 4), [CONTEXT.md](../../CONTEXT.md),
the [constitution](../constitution.md), the [R0 and R1 TDD](tdd-r0-r1.md) and the
[R2 TDD](tdd-r2.md), whose rules and decisions D1 to D33 still hold, ADRs
[0001](../adrs/0001-sign-in-with-oidc-and-revocable-sign-ins.md) to
[0010](../adrs/0010-suggestion-runs-start-agent-turns-that-only-offer.md), and the
two ADRs this TDD proposes:
[0011](../adrs/0011-koach-is-the-oauth-server-for-its-mcp-server.md) (OAuth) and
[0012](../adrs/0012-external-agents-offer-in-one-call-on-a-turn-of-its-own.md)
(offers over MCP). OAuth follows aleph's MCP OAuth (aleph `docs/mcp.md`,
`services/oauth.py`, `routers/oauth.py` and migration `0029_mcp_oauth`), changed
where Koach differs; 5.9 lists what is taken and what is changed.

## 1. Scope

- **R3:** PLAT-4 (OAuth at `/mcp`), PLAT-5 (season setup as one offer), PLAT-6
  (OAuth connections in You), ACC-2 (OAuth for apps that cannot hold a key),
  AGT-20 (Ask first for external agents, now that offers reach MCP), PROP-1 (an
  external agent offers a program), PROP-5 (offering through the MCP server),
  AGT-1 and AGT-2 (an external agent's offers at their Turn, never applied by an
  agent), PRIV-5 (before connecting), UI-2 (Today's offer line for an external
  agent's offer), UI-8 (OAuth connections in You), constitution 5.2 ("hosted MCP
  access uses OAuth").
- **Exit criterion (PRD):** Claude, connected through OAuth, offers a season setup
  that the person applies in Koach (T62).
- **Not here:** the daily review, its job and budget, and the weather (R4);
  Notifications; pause and resume (R5); dynamic client registration (Q7 default,
  awaiting Matt); permissions per connection (Q9 default, awaiting Matt); direct
  API access with a key, which still waits until a script needs it (ACC-2).
  Section 11 lists what R3 leaves for R4 and R5.
- **R2 that R3 builds on and that has not landed** as of this draft: T40 (offers
  and Ask first), T44 (profile and calorie target) and T54 (other seasons) are
  being built now; T41 (offer cards), T42 (off days and confirmations), T48
  (programs), T52 (Instructions and skills as offers) and T55 (R2 acceptance)
  have not started. Section 12 names each R3 ticket's dependence on them. This
  design assumes they land as the R2 TDD describes; where R3 needs something R2
  does not promise, it says so (4, 7.2).
- **R1 is live** on `main` (f1a26e4): the MCP server with API keys (T21),
  sign-in (T04) and the wide layout (T01b) are what R3 extends.

## 2. Domain rules touched

Constitution 7.3. Each rule, where this document designs it, and the ticket whose
proof tests it.

| Rule | Designed in | Proved by |
|---|---|---|
| 1.4 The source is set by the server from the credential | 5.6 (a connection acts as its row, like a key) | T57 |
| 1.9 Failures are explicit | 5.4 (errors before and after the redirect is trusted), 6.3 (refusals reach the agent) | T57, T59 |
| 2.1 Nothing an agent originates takes effect until confirmed | 6.2 (Ask first over MCP drafts), 7 (a setup applies only on Apply) | T59, T61 |
| 2.2 An offer applies whole or not at all, only by the person | 6.6 (Apply is unchanged; no tool applies) | T59, T61 |
| 3.4 Retries are safe; concurrent rules hold | 5.5 (a code redeems once; refresh rotates once), 6.3 (an offer's `id`), 6.4 (an identical open offer is returned) | T57, T59 |
| 4.1 Agents do what the API does, as the agent mode allows | 6.2 (Ask first now holds for external agents) | T59 |
| 4.2 Tool calls visible; offers at their Turn | 6.1 (each MCP offer its own Turn) | T59, T60 |
| 4.3 Agent output validated and rendered safely | 6.3 (lines are the server's; the message is plain text), 5.3 (client metadata is untrusted) | T57, T59, T60 |
| 5.1 Each User's data is their own | 5.4 (a request is bound to one browser and one User) | T57 |
| 5.2 Every credential is revocable on its own; hosted MCP uses OAuth | 5.5, 5.7 | T57 |
| 5.4 Health data goes only to named processors | 5.8 (an agent the person connects; PRIV-5 on the consent page) | T57, T58 |
| 8.2 Telemetry carries no personal data and no conversation text | 5.8, 6.1 (an offer's message) | T57, T59 |
| Terms: External agent, Connection (new), API key | 5 | T57, T58 |
| Terms: Offer, Agent mode, Season | 6, 7 | T59, T61 |

## 3. Architecture

Unchanged from the R1 and R2 TDDs (R1 TDD 3 and 8a, R2 TDD 3, ADRs 0003 and
0008). R3 adds:

- `services/oauth.py`: the authorization server's rules (requests, consent,
  codes, tokens, refresh), following aleph's module of the same name.
  `services/oauth_metadata.py`: fetching a client's metadata document with its
  address checks (5.3). `routers/oauth.py`: the protocol routes, outside `/api`
  (5.2 to 5.5). `routers/oauth_requests.py`: the consent page's API, on
  `PERSON_ONLY`.
- `services/offers/external.py`: an external agent's offer on a Turn of its own,
  Ask first's one-write offers, and the limits on them (6). The catalog's write
  wrapper and `mcp.py` call into it; nothing else does.
- Frontend: the consent page at `/connect/{id}` and its error page, outside the
  four tabs as sign-in is, and the connections list in You › External agents.

The flow, end to end:

1. Claude, given only `https://koach.mattjmcnaughton.com/mcp`, calls it and gets
   `401` naming Koach's protected resource metadata.
2. It reads the two discovery documents and opens the person's browser at
   `/oauth/authorize` with its client ID (an HTTPS URL), a redirect URI, `state`
   and a PKCE challenge.
3. Koach fetches the client's metadata document, checks the redirect URI, stores
   the request, binds it to this browser with a cookie, and sends the browser to
   `/connect/{id}`.
4. The person signs in if they need to, reads who is asking and where Koach will
   send them back, and taps Connect.
5. Koach stores a one-time code on the request and sends the browser to the
   redirect URI with the code, `state` and `iss`.
6. Claude redeems the code with its PKCE verifier at `/oauth/token` and gets an
   access token for an hour and a refresh token. The connection is now a row in
   `api_keys`, named as the person chose.
7. Claude calls `/mcp` with the access token, as Claude Code calls it with a key.
   Its writes and offers carry the connection's name.

## 4. What R3 changes in R1's and R2's shared pieces

- **`api_keys`** gains a connection's columns (5.1). A key's row is unchanged.
  `authenticate_key` becomes `authenticate_agent`, accepting a key or a live
  access token, and `GET /api/api-keys` returns connections beside keys.
- **`sign_in_starts`** gains `return_to`, and `POST /api/auth/start` accepts it,
  limited to `/connect/{uuid}`; the callback lands there instead of on Today
  (5.4).
- **The MCP verifier** in `mcp.py` accepts access tokens and answers a missing,
  revoked or expired credential with `401` and a `WWW-Authenticate` header naming
  the protected resource metadata (5.6).
- **The write wrapper** (`_write` in `services/tools/__init__.py`): R2's `403
  agent_mode_ask_first_mcp` is removed. In Ask first an MCP write is drafted as an
  offer on a Turn of its own (6.2, Q1 default, awaiting Matt), and so is a tool in
  `ALWAYS_OFFERS` in Ask first and Apply directly alike.
- **MCP offers `offer_changes`, `read_offers` and `read_offer`** (R2 kept them off
  MCP). Over MCP `offer_changes` takes an `id` and a `message` (6.3).
- **`offers`** gains `input_digest`, for repeats and identical open offers (6.4).
  `interface` takes `mcp`, as R2 left room for.
- **`offer_changes`** drafts its writes with one dry run over the whole list, for
  every agent, rather than one per write (6.3).
- **A confirm write inside an offer** (`start_program`, `set_off_day`,
  `edit_later_weeks`) may leave out its `basis`; drafting fills it from the
  preview (7.2, D39). The built-in agent's first program uses this too.
- **`PERSON_ONLY`** gains the consent page's operations (5.4). Listing and
  revoking connections are the API key routes, already on it.
- **Today's offer line** names the agent of the newest open offer (9, Q4 default,
  awaiting Matt).
- **R2 gap.** The R2 TDD does not say what a tool in `ALWAYS_OFFERS` does over MCP
  before R3. Since R2 keeps offers off MCP, T52 should refuse those tools over MCP
  in every mode with `403 agent_mode_ask_first_mcp`'s message until T59 replaces
  it. T59's proof covers whichever of them have merged.
- **How T52 plugs in** (T59 landed before T52). The wrapper already decides
  `ALWAYS_OFFERS` over MCP: a tool on it is a one-write offer on its own Turn in
  Ask first and Apply directly, and Read only refuses it, so T52 adds no MCP
  code and no interim refusal. T52 (a) adds its tool names to `ALWAYS_OFFERS` in
  `services/tools/__init__.py`; (b) moves the Instructions and skill write
  operations off `PERSON_ONLY`, or `mcp.offered` never lists them; (c) gives
  each a line in `services/offers/lines.py` (`test_catalog.py` checks it);
  (d) lets its services accept the agent actor when `offer_id` is set, since
  Apply runs the write as the offering agent; and (e) replaces
  `test_mcp_offers.py`'s stand-in (`plan_rest` patched onto `ALWAYS_OFFERS`)
  with `edit_instructions`. If T52 is rebased with R2's interim refusal in
  `_write`, drop it: `AgentModeAskFirstMCPError` no longer exists.

## 5. OAuth for hosted apps (D34 to D36, ADR 0011)

Koach is the authorization server for its own MCP server, as aleph is. It follows
the MCP authorization specification (2025-11-25) and OAuth 2.1 for public
clients: PKCE with S256, no client secrets, client identity by Client ID Metadata
Document, and no dynamic client registration (Q7 default, awaiting Matt).

### 5.1 Storage

```sql
api_keys (
  ...,                         -- id, user_id, name, key_hash, created_at,
                               -- last_used_at, revoked_at from R1
  client_id        text,       -- a connection's client ID (its metadata URL); null for a key
  client_host      text,       -- the host that published the metadata, shown in You
  expires_at       timestamptz,-- the current access token's expiry
  refresh_digest   text,       -- SHA-256 of the current refresh token; unique
  previous_refresh_digest text,-- the one it replaced; unique; presenting it revokes
  refresh_expires_at timestamptz
)
-- a connection's key_hash is its current access token's SHA-256

oauth_requests (
  id uuid,
  client_id text not null, client_name text not null, client_host text not null,
  redirect_uri text not null,
  loopback bool not null,      -- every redirect URI the client lists is loopback
  code_challenge text not null,
  state text,                  -- returned to the client as it came
  binding_digest text not null,-- SHA-256 of the browser's oauth cookie (5.4)
  user_id uuid,                -- the person who answered; cascades with the User
  status text not null,        -- 'pending' | 'approved' | 'denied'
  code_digest text,            -- unique; set on approval
  code_expires_at timestamptz, -- 60 seconds after approval
  code_used_at timestamptz,
  api_key_id uuid,             -- the connection the code created
  expires_at timestamptz not null,  -- 10 minutes after the request
  created_at timestamptz not null
)
```

- A connection is a row in `api_keys`, as the R1 TDD left room for (8a), so the
  external agent's name, the actor, the audit log and revoking are the key's.
  Every new column is nullable and null for a key, so the migration is additive.
- `oauth_requests` is sign-in state, like `sign_in_starts`: it holds no health
  data and has no audit trigger. Each new request deletes rows a day past their
  `expires_at`, so no job is needed. Aleph's `oauth_codes` becomes the code
  columns on the request: one row from request to redemption.
- Tokens and codes are `secrets.token_urlsafe(32)` and stored only as SHA-256
  digests, as keys are (ACC-2). None is ever logged (5.8).

### 5.2 Discovery

- `GET /.well-known/oauth-protected-resource`, also at
  `/.well-known/oauth-protected-resource/mcp`: `{resource: "<origin>/mcp",
  authorization_servers: ["<origin>"], scopes_supported: ["mcp"],
  bearer_methods_supported: ["header"]}`.
- `GET /.well-known/oauth-authorization-server`: the issuer, the two endpoints,
  `response_types_supported: ["code"]`, `grant_types_supported:
  ["authorization_code", "refresh_token"]`, `code_challenge_methods_supported:
  ["S256"]`, `token_endpoint_auth_methods_supported: ["none"]`,
  `client_id_metadata_document_supported: true`, `scopes_supported: ["mcp"]` and
  `authorization_response_iss_parameter_supported: true`. No
  `registration_endpoint`.
- `<origin>` is the configured public origin (`https://koach.mattjmcnaughton.com`
  in production), never the request's `Host`. Both are public, cacheable for an
  hour, and served without CORS, like the rest of Koach.

### 5.3 Client identity: Client ID Metadata Documents

A `client_id` is an HTTPS URL with a path. `services/oauth_metadata.py` fetches
it, ported from aleph's `HttpMetadataFetcher`:

- the host is resolved once, every address must be public (not loopback,
  private, link-local, carrier-grade NAT, multicast or reserved), and the request
  connects to that checked address while TLS verifies the real hostname, so DNS
  rebinding cannot reach an internal address;
- no redirects, a 5 KB cap and a 5-second timeout;
- the document must be JSON whose `client_id` equals the URL, with a
  `client_name`, a non-empty `redirect_uris` list, and
  `token_endpoint_auth_method` absent or `none`.

Nothing is stored per client: the document is fetched for each authorize
request. Any HTTPS client may ask, and the person decides on the consent page. A
redirect URI must match one listed exactly, except that a loopback `http` URI may
use any port (RFC 8252), which is how Claude Code and Amp's CLI receive the code.
The client's name and the hosts are untrusted text: the page shows them as plain
text, cut to 60 characters (constitution 4.3).

Tests and local development use a fetcher that serves fixed documents, injected
as a dependency. A setting that allows loopback metadata URLs exists for the
end-to-end test (T62) only; production refuses to start with it (constitution
5.5).

### 5.4 Authorize, sign-in and consent (D35)

**`GET /oauth/authorize`** needs `response_type=code`, `client_id`,
`redirect_uri`, `code_challenge_method=S256` and a 43 to 128 character
`code_challenge`; `state` is optional, `scope` may only be `mcp`, and `resource`,
when sent, must be `<origin>/mcp` (RFC 8707).

- Until the client and its redirect URI check out, an error goes to
  `/connect/error?code=…` and never to the client, so Koach is not an open
  redirect. After that, errors go to the redirect URI with `error`, `state` and
  `iss`.
- A valid request is stored in `oauth_requests` as `pending`, expiring in 10
  minutes. The response sets the `koach_oauth` cookie, a fresh random value whose
  digest is the request's `binding_digest` (HttpOnly, Secure, SameSite Lax, path
  `/`, 10 minutes), and redirects to `/connect/{id}`. The binding means a request
  started in one browser cannot be approved by sending its link to someone signed
  in elsewhere.
- The authorize route reads no sign-in. The consent page does.

**Signing in on the way.** `/connect/{id}` signed out shows sign-in, which passes
`return_to: "/connect/{id}"` to `POST /api/auth/start`. `sign_in_starts` stores
it, and the callback redirects there instead of `/today`. Only a path matching
`^/connect/[0-9a-f-]{36}$` is accepted; anything else lands on Today, so
`return_to` cannot redirect off Koach. When Claude opens the browser from the
iPhone, it opens Safari or an in-app browser, whose cookies are not the Home
Screen app's (ACC-8): the person signs in there once, and nothing hands off to the
Home Screen app (Q12 default, awaiting Matt).

**The consent page's API**, on `PERSON_ONLY` (browser only, refusing any
`Authorization` header, like the API key routes):

- `GET /api/oauth/requests/{id}` returns the client's name, the host that
  published its metadata, the host it returns to, `loopback`, the agent mode, and
  `status`. A request bound to another browser (`koach_oauth` missing or not
  matching) is `403 oauth_wrong_browser`; an expired one is `410 oauth_expired`.
- `POST /api/oauth/requests/{id}/approve {name}` and `POST
  /api/oauth/requests/{id}/deny` answer it once, with the write check the other
  cookie writes use. The first answer wins with a conditional `pending → approved`
  or `pending → denied` update; a later one is `409 oauth_answered`. Approving
  stores the code's digest and returns `{redirect_to}`, the redirect URI with
  `code`, `state` and `iss`; denying returns it with `error=access_denied`. At most
  10 approvals per User per hour (`429 too_many_approvals`), as in aleph.
- `name` is the connection's name, prefilled with the client's name and editable,
  1 to 60 characters after trimming; "Koach" in any case is refused, so no
  external agent reads as the built-in agent (Q5 default, awaiting Matt).

### 5.5 Tokens and refresh (D36)

`POST /oauth/token`, form-encoded, no client authentication, every response
`Cache-Control: no-store`:

- **`authorization_code`** redeems the code once: `UPDATE oauth_requests SET
  code_used_at = now() WHERE code_digest = :d AND code_used_at IS NULL AND
  code_expires_at > now() RETURNING …`, so two machines cannot both redeem it
  (constitution 3.4). It then checks `client_id`, `redirect_uri`, the PKCE
  verifier against the challenge and `resource`, and, in the same transaction,
  creates the connection's `api_keys` row with the request's `name`, `client_id`
  and `client_host`, writing `api_key_id` on the request. A code presented again
  is `invalid_grant` and revokes the connection it created, since a replayed code
  means it leaked.
- The response is `{access_token, token_type: "Bearer", expires_in: 3600,
  refresh_token, scope: "mcp"}`.
- **`refresh_token`** rotates both tokens on the same row, so You keeps one entry
  per connection. The access token lasts an hour; the refresh token lasts 90 days
  from its last use, matching how long the person stays signed in (ACC-2) (Q6
  default, awaiting Matt). The replaced refresh token's digest moves to
  `previous_refresh_digest`; presenting it again revokes the connection. A
  rotation is a conditional update on the current digest, so two refreshes at
  once give one new pair and one `invalid_grant`.
- Errors are RFC 6749's codes (`invalid_request`, `invalid_grant`,
  `unsupported_grant_type`, `invalid_scope`) with fixed descriptions that never
  quote what was sent.

### 5.6 At `/mcp`

- `authenticate_agent` looks up the Bearer token's digest in `key_hash`. A key
  row works as in R1. A connection row works while `expires_at` is ahead and
  `revoked_at` is null. Every call re-checks the row, its User and the sign-up
  allowlist (ADR 0001).
- The actor is unchanged: source `agent`, `agent_id` the row's ID, interface
  `mcp`. A connection's name shows on what it records and offers (PLAT-6), and the
  audit log records the row (constitution 1.4).
- A missing, unknown, revoked or expired credential is `401` with
  `WWW-Authenticate: Bearer resource_metadata="<origin>/.well-known/oauth-protected-resource",
  scope="mcp"` (and `error="invalid_token"` when one was sent), so the client
  refreshes or starts the flow. T57 pins the header with a test whether FastMCP's
  verifier emits it or `MountMCP` adds it.
- An access token works only at `/mcp`, as a key does: every `/api` route already
  refuses an `Authorization` header. `MountMCP` still refuses any request with an
  `Origin` (R1), so a browser cannot drive `/mcp` with a token; hosted clients
  such as claude.ai call from their servers. T62's production check confirms
  claude.ai sends none.
- `last_used_at` is written at most hourly, as for keys.

### 5.7 Revoking, and what ends a connection

- **Disconnect** in You is `DELETE /api/api-keys/{id}`: it stamps `revoked_at`,
  which ends the access token and the refresh token at once. Disconnecting again
  changes nothing.
- A connection also ends when its refresh token lapses (90 days unused), when a
  code or refresh token is replayed (5.5), when its User leaves the allowlist
  (checked on each call), and with Delete all my data, whose cascade removes its
  row and its requests (ACC-7).
- **Sign out everywhere** ends browser sign-ins only. Connections and keys are
  revoked one by one in You (Q8 default, awaiting Matt).
- **Its open offers.** Revoking a key or disconnecting a connection, in the same
  transaction, closes that agent's open offers as declined, and their cards read
  "Closed: <name> was disconnected" (Q10 default, awaiting Matt). Applied offers
  and what the agent recorded keep its name.

### 5.8 Privacy and telemetry

- **PRIV-5.** The consent page says, above Connect: "Everything <name> reads goes
  to its provider." It also shows the agent mode, which applies to this agent as
  to every other ("Agent mode: Ask first. Change it in You."). The connection is
  one of the "agents the person connects" processors (PRIV-3, constitution 5.4).
- **Framing.** `/connect/{id}` and `/connect/error` are sent with
  `Content-Security-Policy: frame-ancestors 'none'` and `X-Frame-Options: DENY`,
  so no site can frame the page to steal a tap on Connect.
- **Logs and traces.** Telemetry already drops request attributes and query
  strings (`telemetry.py`). R3 adds the token route's form body and every
  `Location` header carrying a code to what is never recorded, and a test that
  runs the whole flow and finds no code, verifier, access token or refresh token
  in any captured span. The callback's pattern of clearing the query string before
  anything logs it (R1 `routers/auth.py`) is reused on `/oauth/authorize`.
- **No model key.** OAuth and MCP never spend the person's model key (ADR 0007).
  Applying an external agent's offer that records a strength session can start
  R2's progression suggestion, which does spend it, as when the agent records it
  directly.

### 5.9 What Koach takes from aleph

| Aleph | Koach |
|---|---|
| Koach-style tokens only at `/mcp`; an identity provider's token never passed through | **Taken** (5.6) |
| Discovery documents, S256 only, no client secrets, single scope `mcp`, no registration endpoint | **Taken** (5.2, Q7 default) |
| Client ID Metadata Documents fetched with public-address, no-redirect, 5 KB and 5 s limits, pinned to the checked address | **Taken** (5.3) |
| Loopback redirect URIs on any port, with a warning on the consent page | **Taken** (5.3, 9, Q13 default) |
| The validated request waits in the signed session | **Changed**: in `oauth_requests`, bound to the browser by a cookie, because Koach's sessions are server-side Sign-ins with no signed session store (5.4) |
| A signed-out learner signs in through `/auth/login?oauth=1` | **Changed**: sign-in takes `return_to`, limited to `/connect/{uuid}` (5.4) |
| Consent shows the client's name and hosts; framing refused | **Taken**, with PRIV-5's line and the agent mode (5.8) |
| A connection takes the client's name | **Changed**: the name is prefilled and editable, and "Koach" is refused (Q5 default) |
| One-time code, 60 s, redeemed atomically; a replay revokes | **Taken**, as columns on the request (5.1, 5.5) |
| Access tokens for an hour; refresh rotates; a replaced refresh token revokes; 30 days from last use | **Taken**, with 90 days to match Koach's sign-in (Q6 default) |
| 10 approvals per learner per hour | **Taken** |
| A hand-made key also calls `/api/v1` with learner powers | **Not taken**: a Koach key works only at `/mcp` (ACC-2) |
| Its own MCP router | **Not taken**: Koach keeps FastMCP (R1 D15) and changes only its verifier |
| Connections listed beside keys in Settings | **Taken** in You › External agents (9) |

## 6. Offers over MCP (D37, D38, ADR 0012)

R2's offers apply unchanged: drafting checks, server-written lines, Apply once
and whole by the person, Not now (R2 TDD 6, ADR 0009). What R3 adds is a Turn
boundary for an external agent, which R2 left open (R2 TDD 11): an MCP agent has
no reply that ends, and its calls sit on one Turn per hour (R1 TDD 8a), so "one
offer per Turn" would group unrelated calls into a card nobody can read.

### 6.1 One offer, one Turn

Each offer from an external agent is drafted whole in one call and gets an agent
Turn of its own:

- `turn_id = uuid5(offer_id, "turn")`, `author = 'agent'`, `agent_id` the key or
  connection, `kind = 'reply'`, `status = 'done'`, and `text` the agent's
  `message` (6.3) or none. The tool call that drafted it is position 0 on that
  Turn, with the offer's ID.
- The offer is created `open` in the same transaction as its writes and its Turn.
  It has no `drafting` phase, because nothing more can join it.
- The hourly Turn keeps everything else the agent does: reads and the writes
  Apply directly runs. The conversation orders Turns by when they started, so an
  offer sits between the calls before and after it.
- The person sees the offer when the conversation or Today next loads. Nothing
  pushes it to an open screen in R3; Notifications come later.

### 6.2 The mode gate for external agents

The catalog's write wrapper decides, as in R2, in the write's transaction after
reading the mode `FOR SHARE`:

| Agent mode | A write tool over MCP | `offer_changes` over MCP | A tool in `ALWAYS_OFFERS` over MCP |
|---|---|---|---|
| Read only | refused, `403 agent_mode_read_only` | refused | refused |
| Ask first | drafted as a one-write offer on its own Turn (6.4) | drafted on its own Turn | drafted as a one-write offer |
| Apply directly | runs at once, on the hourly Turn | drafted on its own Turn | drafted as a one-write offer |

Applying and declining stay on `PERSON_ONLY`, so no MCP tool applies an offer
(AGT-1, constitution 2.2). Reads work in every mode.

### 6.3 `offer_changes` over MCP

The tool takes `{id, title, message, writes: [{tool, arguments}]}`:

- `id` is the offer's ID, a UUID the agent chooses, as every MCP create takes
  (R1 8a). Repeating the call with the same `id` and input returns the offer as
  it stands, open or closed; the same `id` with other input is `409 conflict`.
- `title` is at most 80 characters, as in R2. `message` is the agent's
  explanation, at most 2,000 characters, shown as its reply above the card (PROP-3,
  Q3 default, awaiting Matt). Both are plain text, stored on the Turn and the offer
  only, shown through `SafeText`, and never sent to telemetry (constitution 8.2).
- Each write is a catalog write tool other than `offer_changes`, with the
  arguments its MCP tool takes. A create in it carries the `id` the agent chose,
  stored as the write's `created_id`, so later writes in the list refer to it, as
  a habit refers to the system created before it.
- Drafting checks every write's input with its tool's model and every plan item
  it touches for an outcome (R2 6.3 steps 1 to 3), then runs one dry run over the
  whole list in order, in a savepoint rolled back afterwards. The first refusal
  is returned to the agent with its position and code, and nothing is stored but
  the failed tool call. R2 dry-runs after each drafted write, which repeats the
  earlier ones; `offer_changes` takes the single pass for every agent, the
  built-in one included, so a 50-write call runs 50 writes, not 1,275.
- Lines and the count are the server's (R2 6.3 step 5). The reply to the agent is
  `{offer_id, status: "open", lines, count}`, and the tool's description says the
  person applies it in Koach, that no tool can, and that `read_offer` shows
  whether they did.

### 6.4 Ask first: one write, one card

In Ask first every agent write is an offer (AGT-20), and over MCP a plain write
call has no Turn to join. Each is drafted as an offer of one write, on a Turn of
its own, with no title and no message: a card with its line, Yes and Not now (Q1
default, awaiting Matt).

- The call's reply is `{offered: true, offer_id, line}`, and the MCP
  instructions tell the agent to say so rather than claim it recorded anything.
- **Retries.** An open offer from the same agent with the same `input_digest`
  (the SHA-256 of the canonical tool name and input) is returned instead of
  drafted again, so a client that retries a write makes one card. For a create,
  the offer's ID is `uuid5(created_id, "offer")`, so its retry returns the
  original even after it closes.
- **Dependent writes.** Each one-write offer is dry-run alone, so a write that
  needs another still open, such as a habit in a system not yet applied, is
  refused `404 not_found`. Its MCP message adds: "In Ask first, offer changes that
  depend on each other together with offer_changes."
- The R1 tests that every tool runs through `/mcp` (`test_agent_uses_the_app.py`)
  gain an Ask first pass: each write tool drafts one offer and writes nothing else.

### 6.5 Limits

- At most 50 writes in an offer, as in R2 (`409 offer_too_large`).
- At most 20 open offers from one external agent at a time; the 21st is `409
  too_many_open_offers`, "Ask the person to apply or decline the open offers in
  Koach first" (Q2 default, awaiting Matt). The built-in agent has no such limit:
  it offers once per Turn and the person is watching.
- `message` at most 2,000 characters, `title` at most 80 (`422`).

### 6.6 What the person sees

- An external agent's offer reads like the built-in agent's (R2 9): under the
  agent's message, with its name where the built-in agent shows "Koach", the
  card, and Apply or Yes beside Not now. Apply and Not now work as in R2.
- Today's line names the agent of the newest open offer: "Claude has an offer",
  or "Koach has an offer" for the built-in agent's, still with no count (UI-2, Q4
  default, awaiting Matt). It opens the conversation at that offer.
- You › Agent mode's Ask first line reads "Agents offer every change for you to
  apply, including agents you connect."

## 7. Season setup as one offer (PLAT-5)

### 7.1 What a setup is

A season setup is an `offer_changes` call whose writes create a season and what
it holds, in the order they depend on each other: `create_season`,
`make_season_current`, `add_goal`, `add_system`, `add_habit`,
`set_habit_target`, `add_exercise`, `create_template`, and from R2
`create_program` and `start_program`, `set_progression_rule` and
`set_training_max`. There is no setup tool and no setup table: it is an ordinary
offer, which is what lets the built-in agent and an external agent make the same
one (ADR 0008).

- **Ask first and Apply directly alike.** An external agent asked to "set up my
  season" may write it directly in Apply directly (R1, AGT-21). The MCP
  instructions ask it to offer a setup, or any request that changes more than a
  handful of things at once, as one offer instead, so the person sees it whole
  before it changes anything (Q11 default, awaiting Matt).
- **The count** lists nouns in a fixed order, so a setup reads the same each
  time: season, goal, system, habit, habit target, exercise, workout template,
  program, workout, progression rule, training max, then the rest. For example
  "1 season · 3 goals · 3 systems · 5 habits · 5 habit targets · 2 templates ·
  1 program · 8 workouts". Lines past 8 sit behind "Show all", as in R2.
- `make_season_current`'s line names what it replaces: "Make Summer strength
  current, instead of Spring base". The season it replaces then shows under
  Other seasons (R2 T54).
- **Size.** A setup like the one above is about 30 writes, under R2's 50. A
  larger one is offered in two parts, the second after the first is applied
  (R2's cap of 50, D23, is kept; section 11).

### 7.2 Confirm writes inside an offer (D39)

R2's multi-item changes are a preview and a confirm that names the preview's
`basis` (R2 5.7). An agent cannot preview a program the same offer creates, so
`start_program`, `set_off_day` and `edit_later_weeks` inside an offer may leave
out their `basis` (`slots`, `plan_item_ids`, `planned_workout_ids`):

- drafting takes it from the preview during the dry run, on top of the offer's
  earlier writes, stores it in the write's input, and the line lists what it
  covers ("Start Strength block on Mon 7 Dec: 8 workouts");
- applying checks it again like any confirm: if the preview now differs, such as
  an off day set on one of the dates since, that line is refused with `409
  changed_since_listed`, and nothing in the offer is applied (PROP-4).

`services/confirmations.py` (R2 T42) gains the one helper both use. The built-in
agent's first program (R2 5.5) drafts the same way, so R2's T48 needs no `slots`
from the model either.

### 7.3 Worked example

Claude, connected as "Claude", in Apply directly, offers on Sun 29 Nov 2026 a
setup of 1 season "Winter base" from Mon 30 Nov, made current instead of "Autumn
cut"; 1 goal "Squat 140 kg by March" (reads the estimated one-rep max of the back
squat already in the library); 1 system "Lift three times a week"; 2 habits ("Strength sessions, at least
3 a week" and "Protein, at least 140 g a day") with their targets; 2 templates;
and a 4-week program with Upper A on Monday and Lower A on Thursday, started Mon 7
Dec. That is 11 writes, since `add_goal` creates the goal with its first system
(given an `id` so the habits can name it), counted "1 season · 1 goal · 1 system
· 2 habits · 2 habit targets · 2 templates · 1 program · 8 workouts" (T61: a
goal counts its first system, and making current the season the offer creates
is not a second season). The person sets Thu 10 Dec
as an off day before applying: Apply is refused at "Start Strength block on Mon 7
Dec: 8 workouts" with `changed_since_listed`, no season is created, and the card
reads refused at that line. The person asks Claude again; the fresh offer lists
7 workouts and "Not planned: off day" for 10 Dec, and applies whole.

## 8. External agents in R3

R1 TDD 8a holds. `mcp.py`'s server instructions gain, in R3:

- The agent mode, as `read_profile` returns it: in Ask first, every write
  becomes an offer the person applies in Koach; say so, and offer related changes
  together with `offer_changes`. In Read only, say so and change nothing.
- Use `offer_changes` for a season setup and for anything that changes more than
  a handful of things at once, in any mode but Read only (Q11 default, awaiting
  Matt). Give a short `message` saying why; Koach writes each line itself.
- You cannot apply an offer; the person does, in Koach. `read_offers` shows what
  is already open, so do not offer it again; `read_offer` shows whether it was
  applied.
- Creates in `offer_changes` take an `id` you choose, and later writes in the
  same offer refer to it.

`docs/mcp.md` gains connecting with OAuth (claude.ai: Settings › Connectors › Add
custom connector, with the URL only; the Claude iPhone app then uses the
connector from the same account; Claude Code: `claude mcp add --transport http
koach <origin>/mcp` without a header), offers, and season setup.

The built-in agent changes only by D39: its program offers leave out `slots`.

## 9. Frontend

R1 and R2 TDD 9 hold, with `docs/product/design.md`'s Layout: every screen at
390 × 844 first and at 1440 × 900, with the wide layout's sidebar where the tabs
are. R3 adds:

- **The consent page** `/connect/{id}`, outside the four tabs as sign-in is: on a
  phone a single column at most 512 wide; from `md` the same column centred,
  with no sidebar, since the person arrives from another app. Top to bottom: the
  Koach mark; "Connect <name>?" in the serif; "Published by <host>" and "Returns
  you to <host>"; a stone note when every redirect is loopback, "This app runs on
  a computer. Connect only if you just started it there." (Q13 default, awaiting
  Matt); the name field, prefilled (Q5 default); the agent mode line; PRIV-5's
  line; Connect (pine) and Cancel. States: loading, ready, signed out (sign-in,
  then back), expired ("This request has expired. Start again in <name>."),
  already answered, wrong browser ("Open this link in the browser that started
  it."), too many approvals, and Koach failing to answer, each with a way back to
  Today.
- **The error page** `/connect/error`, for a request Koach refused before
  trusting its redirect: one line per code (client not found, redirect not listed,
  unsupported request), and "Back to Koach".
- **You › External agents** (`fe/routes/you_.agents.tsx`) lists connections and
  keys together, newest first: the name in the serif, "Connected Nov 29 · claude.ai"
  or "Key · created Nov 29", last used to the day, and Disconnect or Revoke, each
  behind a one-line confirmation in a sheet. Above them, "Connect an app": the MCP
  URL with Copy, and "In Claude, add a custom connector with this URL." Creating a
  key stays as R1 built it, below.
- **An external agent's offer** (R2's offer card, T41): its Turn shows the
  agent's name and message, as plain text, then the card. The closed inset for
  a disconnected agent reads "Closed: <name> was disconnected" (Q10 default).
- **Today's line** names the agent (6.6, Q4 default).

## 10. Testing and release gates

R1 and R2 TDD 10 hold: integration tests on Postgres 16 with a fresh database
each, a repeat test for every write and a two-connection test for every
concurrent rule, Playwright at 390 × 844 and 1440 × 900 with one inspected
screenshot per state the ticket names, and `just gate-expensive` as the merge
gate. R3 adds:

- **A fake client.** OAuth tests use a fetcher that serves fixed metadata
  documents, and drive the flow with `httpx` against the app, including a real
  PKCE pair. T62 serves a metadata document from a loopback server, with the
  test-only setting (5.3).
- **Each security rule as a refusal test,** and the ones a quiet regression would
  break proved counterfactually, as accanto's wave proofs do: with the harness
  frozen, each named mutation of the candidate must fail a named assertion, and
  pass again once restored. The pull request records each mutant's diff and
  the assertion it failed. A setup or import failure does not count as evidence.
- **A telemetry test** that runs the OAuth flow and an MCP offer with spans
  captured, and finds no token, code, verifier, message or write argument in any
  of them (constitution 8.2).

**Release gate.** R3 is done when T62's flow passes and, on production with the
owner's own accounts: claude.ai connects through OAuth (Settings › Connectors,
with the URL only), consent completes in Safari on the iPhone, and in the Claude
iPhone app Claude offers a season setup that the owner applies in the Koach Home
Screen app (PRD exit criterion); Claude Code also connects without a header. The
owner keeps screenshots of the consent page, You › External agents with the
connection, and the applied setup's card in the Home Screen app.

## 11. Room left for R4 and R5

- **R4 daily review:** it is the built-in agent's own work and runs as R2's
  suggestion runs; external agents do not run it (AGT-16). Nothing in R3 changes
  that. Its offers count toward nothing in 6.5, which limits external agents only.
- **R4 weather:** `read_weather` reaches MCP through the catalog like any tool;
  its location sits in the profile, which a connection reads as the person's
  data, and PRIV-6's ADR decides precision before it is built.
- **Notifications:** "suggestions ready" is the daily review's, so an external
  agent's offer sends nothing. Whether one should is a question for that slice.
- **R5 pause:** offering a pause is a catalog write like any other, so it reaches
  MCP offers when R5 adds the tool, and its preview's `basis` is filled at
  drafting (7.2).
- **Larger setups:** if real setups exceed 50 writes, raise R2's cap for
  `offer_changes` only; the single dry run (6.3) keeps that affordable.

## 12. Workstreams and order

Each ticket below is one pull request, numbered from T57 so R1's and R2's numbers
stay unique (D40). **Owns** lists the files it creates or changes; two tickets in
the same wave never own the same file, and a file two of them change is listed
under **Shares** in both. **Proof** is what must pass before merge, beyond `just
gate-expensive`. **Counterfactual** is the accanto-style proof (10). Paths follow
the R1 and R2 TDDs: under `src/koach/` unless they start with `tests/`, `docs/` or
`alembic/`; `fe/` is `src/koach/web/frontend/src/`. Where an R2 file has not
landed yet, a ticket names the role it plays; the pull request records the exact
path.

**Files every ticket may touch**: R1 TDD 12's and R2 TDD 12's lists, and
`docs/mcp.md` (one section per ticket).

**New operations and their tools** (each ticket adds its rows to `docs/api.md`;
the protocol routes are not API operations and have no tool):

| Ticket | Operation | Tool |
|---|---|---|
| T57 | GET `/.well-known/oauth-protected-resource`, GET `/.well-known/oauth-authorization-server`, GET `/oauth/authorize`, POST `/oauth/token` | none: OAuth's protocol routes, outside `/api` |
| T57 | GET `/api/oauth/requests/{id}`, POST `/api/oauth/requests/{id}/approve`, POST `/api/oauth/requests/{id}/deny` | `PERSON_ONLY`: granting access is the person's (AGT-22) |
| T57 | GET `/api/api-keys` (gains `connections`), DELETE `/api/api-keys/{id}` (disconnects) | `PERSON_ONLY` (existing) |
| T57 | POST `/api/auth/start` (gains `return_to`) | `PERSON_ONLY` (existing) |
| T59 | POST `/api/offers` over MCP (gains `id`, `message`) | `offer_changes` (`AGENT_ONLY`, now on MCP) |
| T59 | GET `/api/offers`, GET `/api/offers/{id}` | `read_offers`, `read_offer` (now on MCP) |

**Waves.** A ticket starts once everything it depends on has merged. T57 can
start now; T59 starts when R2's T40 merges.

| Wave | Tickets |
|---|---|
| 1 | T57, T59 |
| 2 | T58, T60, T61 |
| 3 (R3 done) | T62 |

**R2 tickets not yet landed that R3 tickets depend on** (T40, T44 and T54 are
being built now):

| R3 ticket | Waits on R2 |
|---|---|
| T57 | none |
| T58 | none |
| T59 | T40 (offers, `offer_changes`, the wrapper's decision); T52 for the `ALWAYS_OFFERS` tools over MCP, which T59 proves for whichever have merged |
| T60 | T41 (offer cards and Today's line) |
| T61 | T40; T42 (`services/confirmations.py`, off days); T48 (programs); T54 (other seasons, for the replaced season) |
| T62 | T55 (R2 acceptance and `tests/e2e/r2/`), and so every R2 ticket |

### Wave 1

**T57 OAuth for hosted apps.** Section 5, D34 to D36, ADR 0011, PLAT-4, PLAT-6,
ACC-2, PRIV-5, constitution 1.4, 3.4, 5.1, 5.2, 8.2.
- Depends on: R1 T04 and T21 (landed). No R2 ticket.
- Owns: `services/oauth.py`, `services/oauth_metadata.py`, `routers/oauth.py`,
  `routers/oauth_requests.py`, `dtos/oauth.py`, `models/oauth_requests.py`, the
  migration (connection columns on `api_keys`, `oauth_requests`,
  `sign_in_starts.return_to`), `tests/unit/test_oauth.py`,
  `tests/unit/test_oauth_metadata.py`, `tests/integration/test_oauth_flow.py`,
  `tests/integration/test_mcp_oauth.py`,
  `docs/adrs/0011-koach-is-the-oauth-server-for-its-mcp-server.md` (status
  update). Shares: `models/api_keys.py`, `services/api_keys.py`
  (`authenticate_agent`, connections in the list, revoking ends both tokens),
  `dtos/api_keys.py`, `routers/api_keys.py`, `mcp.py` (the verifier and the `401`
  header), `services/auth.py`, `routers/auth.py`, `dtos/auth.py` and
  `models/sign_ins.py` (`return_to`), `config.py` (the test-only metadata setting,
  refused in production), `telemetry.py` (the token body and `Location`),
  `middleware.py` (framing headers on `/connect`), `app.py`,
  `services/tools/__init__.py` (the consent operations on `PERSON_ONLY`).
- Proof, with the fake fetcher:
  - the whole flow: both discovery documents carry 5.2's fields; `/mcp` without a
    token is `401` with the `WWW-Authenticate` header; authorize redirects to
    `/connect/{id}` and sets `koach_oauth`; approve returns the redirect with
    `code`, `state` and `iss`; the token response has 5.5's fields and
    `no-store`; `tools/list` with the access token works; `record_entry` stores a
    measurement whose source is agent with the connection's name, and its audit
    row names the connection's row;
  - PKCE and codes: a wrong verifier is `invalid_grant` and creates no row; a code
    redeemed twice is refused and revokes the connection it created; a code 61
    seconds old is refused; a different `redirect_uri` at the token route is
    refused; two redemptions at once from two connections give one connection;
  - authorize: `plain` or a missing challenge, an `http` client ID, a document
    whose `client_id` differs, a redirect not listed, and a `resource` other than
    `/mcp` each land on `/connect/error` and never on the redirect URI; a
    loopback redirect on another port is accepted with `loopback` true;
  - consent: without the `koach_oauth` cookie, or from another User, approve is
    refused; a second answer is `409 oauth_answered`; the 11th approval in an hour
    is `429`; deny redirects with `access_denied`; "Koach" as the name is `422`;
    the consent routes refuse an `Authorization` header;
  - refresh: it rotates; the old access token stops; presenting the previous
    refresh token revokes the connection; a refresh token 90 days unused is
    refused; two refreshes at once give one new pair; Disconnect stops access and
    refresh at once; an address removed from the allowlist stops the next call;
    Delete all my data removes the connection and its requests;
  - an access token sent to `/api` is refused, as a key is; a request with an
    `Origin` to `/mcp` is still `403`;
  - metadata: a host resolving to a loopback, private, link-local or carrier-grade
    NAT address, a redirect, a body over 5 KB and a slow server are each refused;
    the connection goes to the checked address;
  - sign-in: `return_to` of `/connect/<uuid>` lands there after the callback;
    `//example.com`, `https://example.com/connect/<uuid>` and `/today?x` land on
    Today;
  - telemetry: spans captured over the whole flow hold no code, verifier, access
    token or refresh token; `/connect` responses carry the framing headers.
- Counterfactual: skipping the PKCE comparison, redeeming without the
  `code_used_at IS NULL` condition, matching redirect URIs by prefix, skipping the
  binding check, letting the fetcher follow redirects, and skipping the
  `previous_refresh_digest` check each fail a named assertion above.
- Builds to the defaults of Q5 to Q10, Q12 and Q13, awaiting Matt.

**T59 Offers over MCP.** Section 6, D37, D38, ADR 0012, AGT-1, AGT-2, AGT-20,
PROP-3, PROP-5, constitution 2.1, 2.2, 3.4, 4.1 to 4.3, 8.2.
- Depends on: R2 T40 (being built); R2 T52 for the `ALWAYS_OFFERS` tools.
- Owns: `services/offers/external.py`, the migration (`offers.input_digest`),
  `tests/integration/test_mcp_offers.py`,
  `docs/adrs/0012-external-agents-offer-in-one-call-on-a-turn-of-its-own.md`
  (status update). Shares: `mcp.py` (`offer_changes`, `read_offers` and
  `read_offer` offered; the instructions in 8; messages for the new codes),
  `services/tools/__init__.py` (the wrapper's MCP rows in 6.2, removing
  `agent_mode_ask_first_mcp`), `services/tools/offers.py` (`id` and `message`),
  `services/offers/__init__.py` (the single dry run, `input_digest`, the
  identical open offer, the cap), `models/offers.py`, `services/conversation.py`
  (an offer's own Turn), `services/api_keys.py` (revoking closes open offers),
  `tests/integration/test_agent_uses_the_app.py` (the Ask first pass).
- Proof, with a key (T57 not needed):
  - Ask first: `record_entry` over MCP stores one open offer on a Turn of its own,
    named for the key, with the line "Steps today: 8,000", and no measurement; the
    same call again returns the same offer; Apply records it with source agent and
    the key's name; a habit naming a system that is only in another open offer is
    `404 not_found` with 6.4's hint;
  - `offer_changes` in Apply directly with three writes, the third referring to
    the first's `id`, stores one open offer on its own Turn whose text is the
    message; a repeat returns it; the same `id` with other writes is `409
    conflict`; a write refused in the dry run stores nothing but the failed call,
    and the error names its position; reads and a direct write before and after
    stay on the hourly Turn;
  - Read only refuses `offer_changes` and every write; no MCP tool applies or
    declines; the 21st open offer from one key is `409 too_many_open_offers`, and
    another key can still offer;
  - revoking the key closes its open offers as declined in the same transaction,
    and Apply on one is `409 offer_closed`;
  - `edit_instructions` over MCP is drafted in Ask first and in Apply directly, if
    T52 has merged;
  - the Ask first pass of `test_agent_uses_the_app.py`: each write tool over
    `/mcp` drafts one offer with a line and writes nothing else;
  - a 50-write `offer_changes` runs its dry run once (counted through the tools'
    `run`);
  - telemetry: spans captured over an MCP offer hold neither its message nor any
    write argument.
- Counterfactual: running an Ask first MCP write directly instead of drafting,
  dropping the identical-open check, putting the offer on the hourly Turn, and
  counting the cap from 0 so 21 are allowed each fail a named assertion above.
- Builds to the defaults of Q1 to Q3, Q10 and Q11, awaiting Matt.

### Wave 2

**T58 Connecting on screen.** Section 9, PRIV-5, PLAT-6, UI-8.
- Depends on: T57. No R2 ticket.
- Owns: `fe/routes/connect.$requestId.tsx`, `fe/routes/connect.error.tsx`,
  `fe/features/connect/`, `fe/features/you/ConnectionsCard.tsx`,
  `fe/tests/e2e/connect.spec.ts`. Shares: `fe/routes/you_.agents.tsx`,
  `fe/features/you/ApiKeysCard.tsx` (one list with connections),
  `fe/routes/sign-in.tsx` (passing `return_to`).
- Proof: Vitest for the name rule (1 to 60 characters, "Koach" refused) and the
  rows' wording; Playwright with the fake fetcher, at 390 × 844 and 1440 × 900,
  screenshots of the consent page ready, with the loopback note, expired, already
  answered, wrong browser and the error page; signed out, Connect leads through
  sign-in back to the same request; Cancel returns `access_denied` to the fake
  client; You lists a connection and a key, Disconnect asks and then shows it gone,
  and Copy puts the MCP URL on the clipboard. Every control is at least 44 points.
- Builds to the defaults of Q5, Q12 and Q13, awaiting Matt.

**T60 External agents' offers on screen.** Section 6.6, 9, UI-2, AGT-2, PROP-3.
- Depends on: T59; R2 T41.
- Owns: `fe/tests/e2e/mcp-offers.spec.ts`. Shares: R2's offer card component
  (the agent's name and message), `fe/features/conversation/TurnItem.tsx` (an
  external agent's offer Turn), R2's Today offer line (naming the agent), R2's
  agent mode section (the Ask first line).
- Proof: Playwright at both sizes, with offers stored through `/mcp` by a key:
  screenshots of an external agent's one-write card in Ask first, a summary card
  under its message, the closed inset after Disconnect, and Today's line reading
  "Claude has an offer" while Claude's is the newest open one and "Koach has an
  offer" once the built-in agent's is; a message holding Markdown links and HTML
  shows as plain text; Apply on Claude's card records with Claude's name.
- Builds to the defaults of Q3, Q4 and Q10, awaiting Matt.

**T61 Season setup as one offer.** Section 7, D39, PLAT-5, PROP-1, PROP-4, PROP-9.
- Depends on: T59; R2 T40, T42, T48, T54.
- Owns: `tests/integration/test_season_setup_offer.py`. Shares:
  `services/confirmations.py` (the basis filled at drafting), the program start,
  off day and later-weeks services (accepting no `basis` inside an offer),
  `services/offers/lines.py` (the noun order and `make_season_current`'s line),
  `mcp.py` (the setup instructions), `agents/instructions.py` (no `slots` in the
  built-in agent's program offers).
- Proof:
  - 7.3's worked example over MCP: one offer with the count shown there;
    `start_program` drafted without `slots` stores the 8 dates; Apply creates
    everything in one transaction, Winter base is current, Autumn cut is listed
    under Other seasons, and Today shows the new habits;
  - with an off day set on Thu 10 Dec after drafting, Apply is refused at the
    start line with `changed_since_listed`, and no season, goal or template exists;
  - the same setup in Ask first drafts the same offer;
  - the built-in agent's first program, with the stub model, drafts without
    `slots` and applies.
- Counterfactual: committing each write in its own transaction leaves a season
  after the refused Apply, and skipping the basis check at Apply plans a workout
  on the off day; each fails a named assertion above.
- Builds to the default of Q11, awaiting Matt.

### Wave 3

**T62 R3 acceptance.** PRD R3 exit criterion, 10.
- Depends on: every R3 ticket; R2 T55.
- Owns: `tests/e2e/r3/`.
- Proof: a Playwright flow on the phone viewport with a scripted MCP client and a
  metadata document served from loopback: the client calls `/mcp` and gets `401`,
  discovers, opens `/oauth/authorize`; the person signs in, names the connection
  "Claude" and connects; the client redeems the code, offers 7.3's setup with
  `offer_changes`, and refreshes its token once; the person opens Koach, sees
  "Claude has an offer" on Today, applies the setup, and Season shows it; the
  person disconnects Claude in You, and the client's next call is `401`. Then the
  release gate in 10, on production, by the owner.

## Open questions for the owner

Product decisions the PRD did not settle. With the owner away and overnight work
authorized through R4, each takes the AI's recommendation as a **default
(recommendation), awaiting Matt**. Builders build to the default; the owner can
veto any, and a veto changes this table, the body where the default is marked,
and the tickets named. The PRD, `CONTEXT.md` and `design.md` carry the same
defaults, labelled the same.

| # | Question | Default (recommendation), awaiting Matt | Tickets built to it |
|---|---|---|---|
| Q1 | In Ask first, what does a plain write from an external agent do, now that offers reach MCP? Its calls have no reply that ends, so it has no Turn to gather writes into | **Default, awaiting Matt:** Each write call becomes an offer of one write on a Turn of its own, a card with Yes and Not now. Writes that depend on each other must come together through `offer_changes`; the refusal says so. The alternative, refusing plain writes and requiring `offer_changes`, breaks agents that do not know Koach | T59 |
| Q2 | Should an external agent be limited in how many offers it leaves open? | **Default, awaiting Matt:** Yes, 20 open offers per agent; the 21st is refused with "Ask the person to apply or decline the open offers first". It keeps a looping agent from burying the conversation | T59 |
| Q3 | Does an external agent's offer show its own explanation above the card, as the built-in agent's reply does? | **Default, awaiting Matt:** Yes: a `message` of at most 2,000 characters, plain text, marked with the agent's name, never Markdown | T59, T60 |
| Q4 | Today's line reads "Koach has an offer" (R2 Q15). What should it say when Claude made the offer? | **Default, awaiting Matt:** Name the agent of the newest open offer: "Claude has an offer". Still one line and no count | T60 |
| Q5 | What is a connection called, given that the client names itself? | **Default, awaiting Matt:** The client's name, prefilled on the consent page and editable there, 1 to 60 characters; "Koach" is refused so no external agent reads as the built-in agent; the publishing host always shows beside it | T57, T58 |
| Q6 | How long does a connection last without use? Aleph uses 30 days from the refresh token's last use; Koach keeps a browser signed in for 90 | **Default, awaiting Matt:** 90 days from last use, matching ACC-2; access tokens last an hour and refresh tokens rotate, with a replayed one revoking the connection | T57 |
| Q7 | Should Koach accept dynamic client registration for clients that do not publish a metadata document? | **Default, awaiting Matt:** No, as in aleph: Claude, Claude Code and Amp use Client ID Metadata Documents, and registration is deprecated in the next revision of the specification. Add it only if a client the owner uses needs it | T57 |
| Q8 | Does Sign out everywhere also disconnect apps and revoke keys? | **Default, awaiting Matt:** No: it ends browser sign-ins. Connections and keys are revoked one by one in You, and Delete all my data and leaving the allowlist end them all | T57 |
| Q9 | Can a connection be limited to reading, apart from the agent mode? | **Default, awaiting Matt:** No: one scope, `mcp`. The agent mode governs every agent alike (AGT-20); permissions per agent can follow if a real need appears | T57 |
| Q10 | When a key or connection is revoked, what happens to its open offers? | **Default, awaiting Matt:** They close in the same step, reading "Closed: <name> was disconnected", so a misbehaving agent leaves nothing to tap by mistake. Applied offers and entries keep its name | T57, T59, T60 |
| Q11 | In Apply directly, should an external agent offer a season setup as one card, or write it directly as the person asked? | **Default, awaiting Matt:** Offer it: the MCP instructions ask agents to use `offer_changes` for a setup and for anything that changes more than a handful of things at once. Nothing enforces it; an agent that writes directly is within Apply directly | T59, T61 |
| Q12 | Claude on the iPhone opens consent in Safari or an in-app browser, not the Home Screen app, whose cookies are separate (ACC-8). Is signing in there acceptable? | **Default, awaiting Matt:** Yes: the person signs in once in that browser, and nothing hands off to the Home Screen app. A handoff would need a token passed between them, which is a credential in a URL | T57, T58 |
| Q13 | May apps that receive the code on the person's own computer (Claude Code, Amp's CLI) connect through OAuth, given any local program could claim their name? | **Default, awaiting Matt:** Yes, with a stone note on the consent page: "This app runs on a computer. Connect only if you just started it there." API keys stay for those who prefer them | T57, T58 |

## Decisions

Each shows the AI's recommendation, adopted as a **default (recommendation),
awaiting Matt**: builders build to them, and the owner can veto any. Approved
choices will be marked **Approved** with the date.

| # | Decision | Status |
|---|---|---|
| D34 | OAuth for hosted apps | **Default (recommendation), awaiting Matt:** Koach is the authorization server for its MCP server, following aleph: discovery documents, Client ID Metadata Documents fetched with address checks, PKCE S256, public clients, one scope `mcp`, no registration endpoint, tokens that work only at `/mcp` (5, ADR 0011) |
| D35 | Authorize requests and consent | **Default (recommendation), awaiting Matt:** a request is a row in `oauth_requests`, bound to the browser by a cookie, answered once at `/connect/{id}` through `PERSON_ONLY` routes; sign-in returns only to `/connect/{uuid}`; errors go to the client only once its redirect is trusted (5.4) |
| D36 | Connections | **Default (recommendation), awaiting Matt:** a connection is a row in `api_keys` with its client's columns, acting as an external agent exactly as a key does; tokens and codes are stored as digests; a code redeems once and a replay revokes; access tokens last an hour and refresh tokens rotate, last 90 days from last use, and revoke the connection when replayed (5.1, 5.5, 5.6) |
| D37 | Offers over MCP | **Default (recommendation), awaiting Matt:** an external agent's offer is drafted whole in one call, `offer_changes` with an agent-chosen `id`, a title and a message, and sits on a Turn of its own; the hourly Turn keeps everything else; `offer_changes` dry-runs its whole list once for every agent (6.1, 6.3, ADR 0012) |
| D38 | Ask first for external agents | **Default (recommendation), awaiting Matt:** each MCP write in Ask first, and each `ALWAYS_OFFERS` tool in Ask first and Apply directly, becomes a one-write offer on its own Turn; an identical open offer is returned instead of drafted again; at most 20 open offers per external agent; revoking closes its open offers (6.2, 6.4, 6.5, 5.7) |
| D39 | Confirm writes inside offers | **Default (recommendation), awaiting Matt:** `start_program`, `set_off_day` and `edit_later_weeks` inside an offer may leave out their `basis`; drafting fills it from the preview on top of the offer's earlier writes, and applying checks it again as for the person (7.2) |
| D40 | Ticket numbering | **Default (recommendation), awaiting Matt:** R3 tickets are T57 onward, after R2's T40 to T56 |

### Changes applied to other documents

On 2026-11-29, for the defaults above, each labelled "default (recommendation),
awaiting Matt" where it appears: the PRD (ACC-2 for Q6 to Q8, AGT-20 for Q1,
PLAT-4 for Q7 and Q9, PLAT-5 for Q11, PLAT-6 for Q5 and Q10, UI-2 for Q4, and a
settled entry in section 11), `CONTEXT.md` (Connection added; External agent and
Offer updated), `design.md` (the consent page, connections in You, and Today's
offer line for Q4), and the ADR index. ADRs 0011 and 0012 carry the same status.
Not changed: the constitution, whose 5.2 already says hosted MCP access uses
OAuth; the R2 TDD, whose section 11 leaves this to R3 (its 4 notes the one R2 gap
T52 should close); and `docs/api.md` and `docs/mcp.md`, which each ticket updates
in its own section.
