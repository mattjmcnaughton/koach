# API Reference

The committed [`openapi.json`](openapi.json) is the reference (U13). After changing a
route, run `just gen-api` to regenerate it and the frontend's `src/lib/api.gen.ts`;
`tests/unit/test_openapi.py` and `just typecheck-fe` fail when either is stale.

## Conventions (T02)

- **Errors.** Every failure is `{"error": {"code", "message", "details"}}`, where
  `details` is a list of `{"field", "problem"}`. Validation errors are
  `422 validation_failed` and name each field and its problem, never the input.
  Unexpected failures are `500 internal_error` and never include their cause.
- **Not yours is not found.** An identifier that belongs to another User returns
  the same `404 not_found` as one that does not exist (`koach.errors.NotFoundError`).
- **Request IDs.** Every response carries `X-Request-ID`. A caller's own ID is kept
  when it is 1 to 128 characters of `A-Z a-z 0-9 . _ -`; otherwise the server
  assigns one. The ID is bound to every log line of the request.

## Health

| Method | Path | Description |
| ------ | ---- | ----------- |
| GET | `/healthz` | Liveness probe — returns 200 if the process is alive |
| GET | `/readyz` | Readiness probe — returns 200 if the service is ready to accept traffic |

## Sign-in (T04)

Every route except the health probes and the three below marked "anyone" needs a
Sign-in: the `koach_sign_in` cookie (`HttpOnly`, `SameSite=Lax`, `Secure` on
https), renewed for 90 days on every response. Without one the answer is
`401 not_signed_in`, as it is once the User's address leaves `SIGN_UP_ALLOWLIST`.
These routes refuse any `Authorization` header with `403 browser_session_required`:
API keys work only at `/mcp` (D15). The sign-in routes are on `PERSON_ONLY`
(ADR 0008): `/me` and signing out also refuse, in their services, any actor that
is not the person on the web (`403 browser_only`); starting a sign-in acts for no
User yet, so it takes no actor. Every write must send Koach's own `Origin`
(`403 foreign_origin` otherwise) and a JSON body (`415 unsupported_media_type`
otherwise).

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Start signing in | POST `/api/auth/start` `{time_zone, language, switch, return_to}` → `{url}` | anyone, browser only | Each call starts a new sign-in; the page sends the browser to `url`. An unknown time zone is `400 time_zone` |
| Finish signing in | GET `/api/auth/callback` (the provider's redirect) | anyone, browser only | Consumed once: a repeat lands on `/sign-in?refused=expired` |
| The signed-in User | GET `/api/auth/me` → `{user_id, email, profile}` | person, browser only | A read |
| Sign out | POST `/api/auth/sign-out` → `{logout_url}` | person, browser only | Ends this Sign-in; then the browser goes to `logout_url`, which ends the provider's session and returns to `/sign-in` |
| Sign out everywhere | POST `/api/auth/sign-out-everywhere` → `{logout_url}` | person, browser only | Ends every Sign-in of the User |

The callback sends a refused sign-in to `/sign-in?refused=<code>`: `not_allowed`
(the address is not on the list), `unverified`, `expired`, `failed` or
`unavailable`. The sign-in page shows a message for each.

## Request access

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Request access | POST `/api/access-requests` `{email, website?}` → `202 {requested: true}` | anyone, browser only | One row per lowercased address; repeats change nothing |

The one write besides sign-in that needs no Sign-in. It still needs Koach's
`Origin` and a JSON body. The answer is the same for a new, repeated or
allowlisted address, and when the hidden `website` field is filled (that request
is not stored), so the form reveals nothing about who uses Koach. Past
`ACCESS_REQUESTS_PER_HOUR` (default 100) new rows in the last hour, from
everyone, it answers `429 too_many_requests`. A request admits no one.

## Profile and Delete all my data (T10)

Browser only, like the sign-in routes: a Sign-in cookie, no `Authorization` header
(`403 browser_session_required`), Koach's own `Origin` and JSON bodies.
Agents read and change the profile through the catalog tools `read_profile` and
`edit_profile` (ADR 0008), as the agent mode allows. Delete all my data is on
`PERSON_ONLY`: its service also refuses any actor that is not the person on the
web (`403 browser_only`), so no agent credential can delete the User.

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Read the profile | GET `/api/profile` → `{time_zone, units, agent_mode, birth_date, sex, height_cm, activity_level, calorie_aim, home_place}` | person; agents (`read_profile`) | A read; each calorie input is `null` until set, and `home_place` (`{id, name, area}`) too (T63) |
| Change the profile | PATCH `/api/profile` `{time_zone?, units?, birth_date?, sex?, height?: {value, unit: cm\|in}, activity_level?, calorie_aim?, home_place?: {id, name}}` → the profile | person; agents (`edit_profile`) | Sets the values given; setting them again writes nothing. `null` clears a calorie input (T44) or the home city (T63). `home_place` is a `GET /api/places` result's `id` and the `name` searched: the server searches again and keeps that result's name, area and coordinates rounded to 0.01°, so no client sends coordinates; a name whose search lacks the ID is `422 place_not_found`, and any other field in it `422 validation_failed`. A zone `zoneinfo` does not know, units other than `metric` and `us`, sex other than `female` and `male`, an unknown activity level, a birth date not before today, a height not above 0 and below 300 cm, or an aim outside −2,000 to 2,000 is `422 validation_failed`. A height in inches is kept in cm exactly (71 in is 180.34 cm). No entry's date moves |
| Delete all my data | POST `/api/delete-all-my-data` → `{logout_url}` | person only (`PERSON_ONLY`) | Removes the User and, by cascade, every row of theirs, the audit log and every Sign-in; then the browser goes to `logout_url`. Again: `401 not_signed_in`, nothing changes |

## Model key (T19a)

The signed-in User's OpenRouter key (ADR 0007), with the sign-in rules above:
browser only, so API keys, MCP and agents get `403 browser_session_required`,
and the service refuses any agent actor (`403 browser_only`). The key is accepted once and never returned. Responses are
`{source, hint, limit_usd, limit_reset}`: `source` is `own`, `provisioned` or
`null`, `hint` the last four characters, and a provisioned key's limit in US
dollars per `daily`, `weekly` or `monthly` period (`null`: in all).

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Read the key | GET `/api/model-key` | person, browser only | A read |
| Save an own key | PUT `/api/model-key` `{key}` | person, browser only | Checked with OpenRouter first; saving again stores the same key. Refusals: `422 model_key_invalid` (not `sk-or-…`), `422 model_key_rejected` (OpenRouter refused it, or a management key), `502 model_key_unavailable`, `409 model_key_provisioned` |
| Remove an own key | DELETE `/api/model-key` | person, browser only | Removing again changes nothing. `409 model_key_provisioned` for a key Koach provides |

## Entries and measurements (T11)

The person's own log, with the sign-in rules above: a Sign-in cookie, no
`Authorization` header, Koach's own `Origin` and JSON bodies. Every write here has
the person as its source; agents record through the tool catalog (T19), which
calls the same services with the agent's credential, so no body has a `source`
(constitution 1.4) and one sent anyway is `422 validation_failed`. An entry needs
only its kind and local date; every value is optional and `null` means unknown,
never 0 (constitution 1.1, 1.8).

A measurement's `value` goes in as `{value, unit}` with a decimal string: steps in
`count` (whole), sleep in `h` (at most 24), body weight in `kg` or `lb`; anything
else, on a record or an edit, is `422 validation_failed` naming `value`. It comes out in
metric as a decimal string, with `estimated` naming the values that are estimates
(D10): an agent's marks stay until the person sets the value, and a value set to
`null` loses its mark.

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Read the log | GET `/api/entries?from=&to=` → `{entries}` | person; agents (`list_entries`) | A read. Dates inclusive, at most a year apart; deleted entries are absent. Optional `measurement_kind` keeps only that kind's measurements, and `limit` (1–50) only the newest that many, still oldest first |
| Read an entry | GET `/api/entries/{id}` | person; agents (`read_entry`) | A read; another User's or a deleted entry is `404` |
| Record a measurement | POST `/api/measurements` `{id, kind, local_date, local_time?, value?}` | person; agents (`record_entry`) | The client-chosen `id`: repeating returns the original, different input is `409 conflict`. Steps and sleep are a day's total (LOG-5): recording one for a date that has one replaces it, and two at once leave one. Body weight can be recorded several times a day |
| Edit a measurement | PATCH `/api/measurements/{id}` `{local_date?, local_time?, value?}` | person; agents (`edit_measurement`) | Sets what is given; setting it again changes nothing. The person's value clears its estimate mark. Moving a day total onto a date that has one is `409 conflict` |
| Delete an entry | DELETE `/api/entries/{id}` → `204` | person; agents (`delete_entry`), any kind | Soft delete; deleting again, or an ID that isn't the User's, changes nothing |

An agent may edit or delete any entry, the person's too, as the agent mode allows
(ADR 0008): in Read only every write tool is refused with `403
agent_mode_read_only`. An edit keeps the entry's `source`, and the audit log names
the agent that made it (constitution 1.4). An agent's write never clears an
estimate mark (1.5).

## Agent mode and the conversation (T19)

Browser only, with the sign-in rules above. The User has two agent modes (D20,
T80, ADR 0020), each `read_only`, `ask_first` (T40) or `apply_directly` (the
default): `agent_mode` governs Koach's built-in agent and its suggestion runs,
and `external_agent_mode` every external agent over `/mcp`, each key and
connection alike. Only the person reads them here and changes them: the
services refuse any agent actor (`403 browser_only`), and no tool changes
either; agents read both in `read_profile`. Reading the conversation and sending a Turn
are the person's too: their services refuse any agent actor the same way.

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Read the agent modes | GET `/api/agent-mode` → `{agent_mode, external_agent_mode}` | person, browser only | A read |
| Set the built-in agent's mode | PUT `/api/agent-mode` `{agent_mode}` → `{agent_mode, external_agent_mode}` | person, browser only | Setting it again writes nothing. Waits for a write of the built-in agent in flight |
| Set external agents' mode | PUT `/api/agent-mode/external` `{external_agent_mode}` → `{agent_mode, external_agent_mode}` | person, browser only | Setting it again writes nothing. Waits for an external agent's write in flight (T80) |
| List conversations | GET `/api/conversations?open_offers=&before=&limit=` → `{conversations, resume, open_offers}` | person, browser only | A read. Newest first by last Turn, archived ones left out; `open_offers=true` keeps only those holding an open offer. Each row has its `title`, `started_by` (`person`, `external_agent`, `suggestion_run`), the agent's name, a `preview` of its newest words (with its `agent_id`: `koach` for Koach's own, whose words are Markdown, T86), its open offers with the newest one's Turn, and `unread` for an agent's or a suggestion's conversation changed since it was last opened. `resume` is what Tell Koach opens: a conversation with a reply running, else the newest the person started if its last Turn is under 2 hours old, else `null` (a new chat). `open_offers` counts across every conversation (T81, ADR 0017) |
| Read a conversation | GET `/api/conversations/{id}?before=&limit=` → `{id, title, started_by, archived, turns, agent_mode}` | person, browser only | A read. `agent_mode` is external agents' mode in an external agent's conversation (T80). Turns oldest first, each with its tool calls as references; a reply still `running` past the timeout reads `failed`. An `ask_clarifying_question` call carries its `question` and two to four `options`; the reply ends there, and the person's next Turn is the answer (T20). Each Turn has a `kind`: `reply`, or `suggestion` for an agent Turn Koach started on its own after a recorded strength session or a qualifying run (T85), with no `reply_to`; one that offered nothing is hidden (T51, TDD R2 7). While a suggestion runs, Tell Koach is `409 reply_running`. `photo_count` is how many photos came with it. A `show_chart` call carries its `chart`: the series as `/api/series` read it when shown, so a replayed Turn draws it as it was (T86); `null` for every other call |
| Rename, archive or mark seen | PATCH `/api/conversations/{id}` `{title?, archived?, seen?}` → the row | person, browser only | Setting the same again changes nothing. Archiving hides it from the list and deletes nothing |
| Tell Koach | POST `/api/conversation/turns` `{id, text, photos?, conversation_id?, starter?}` → `text/event-stream` | person, browser only | `id` is the client's: resending a Turn whose reply is `done` replays it without running Koach; after a `failed` reply it starts a new one, given the failed reply's tool calls. The same `id` with other text, photos or conversation is `409 conflict`. `conversation_id` is the conversation it goes in, made by its first message under the client's ID and titled from its words; without it the 2-hour rule picks one. An external agent's conversation is `409 conversation_read_only`. `photos` are up to 4 photos of anything as base64 (JPEG, PNG or WebP, each at most 4,000,000 characters); a Turn has words, photos or both. Each is re-encoded, dropping EXIF location and every other tag, passed to the model and never kept. One that cannot be read is `422 photo_unreadable` before the stream. `starter` (`interview_instructions` or `draft_skill`) adds a fixed paragraph to this reply's instructions (T52) |
| Stop a reply | POST `/api/conversation/turns/{agent_turn_id}/stop` → `{stopped}` | person, browser only | The words streamed so far are saved as the reply, `done`, and a drafted offer opens. One already ended is left alone: `stopped: false` |

Refusals come before the stream, as ordinary errors: `409 reply_running` while a
reply of this User runs, `503 agent_busy` when the Box already runs its limit of
replies, `409 model_key_required` without a model key. `before` must carry its
time zone, such as `2026-11-29T10:00:00Z`. The stream sends
`started`, then `tool_start` (a step beginning, shown live), `tool_call`, `offer` and `text` events, then exactly one `done`
(with the Turn's `offer_id` when it drafted one) or `error`, with a heartbeat comment every 15 seconds. The reply runs on its own:
closing the stream stops nothing, and the saved reply is read back with GET. The model sees only the Turns of the conversation being answered (ADR 0017).

Every agent write goes through the tool catalog's wrapper: in Read only it is
`403 agent_mode_read_only` and stores nothing, while reads still run. The
catalog's tools are `read_profile` (GET `/api/profile`) and `record_entry`
(POST `/api/measurements`, measurements only until T20); an entry Koach records
gets an ID derived from its Turn and the call's position, so running the call
again returns it.

## API keys and MCP (T21)

API keys let an external agent reach Koach's MCP server at `/mcp`, and nowhere
else (D15, ACC-2). The key routes are credential routes: browser only, with the
sign-in rules above, so they refuse any `Authorization` header, an API key
included (`403 browser_session_required`), and no catalog tool reaches them.

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| List keys and connections | GET `/api/api-keys` → `{keys, connections}` | person, browser only | A read. Revoked ones too, newest first; never a key or token. A connection adds `client_host` (T57) |
| Create a key | POST `/api/api-keys` `{id, name}` → `{id, name, created_at, last_used_at, revoked_at, key}` | person, browser only | The client-chosen `id`: repeating returns the row with `key: null`, since the key is shown once; the same `id` with another name is `409 conflict` |
| Revoke a key or disconnect | DELETE `/api/api-keys/{id}` → the row | person, browser only | Stamps `revoked_at`, which for a connection ends its access and refresh tokens at once; again changes nothing. Another User's is `404` |

A key is `secrets.token_urlsafe(32)`, stored only as its SHA-256, with no
expiry. Sent to any `/api` route it is refused; at `/mcp` it is checked on every
call with its User and the sign-up allowlist. `last_used_at` is written at most
once an hour.

The three key routes are on `PERSON_ONLY` (ADR 0008). The MCP server registers
every catalog tool except `ask_clarifying_question` (AGT-2a) and any tool whose
operation is on `PERSON_ONLY`, so a tool added to the catalog reaches external
agents with nothing else to change. Over MCP a create takes the agent's own
`id`, so a retry returns the original. Each call is saved as a tool call on the
key's Turn for the hour, which the conversation shows with the key's name
(`agent_name`). See [MCP](mcp.md) for clients.

## OAuth for hosted apps (T57)

Koach is the OAuth authorization server for its MCP server (ADR 0011, R3 TDD 5):
PKCE S256, public clients identified by Client ID Metadata Documents, one scope
`mcp`, no registration endpoint. A completed flow creates a **connection**: a
row in `api_keys` with the client's ID and host, which acts at `/mcp` exactly as
a key does and appears in `connections` above.

The protocol routes sit outside `/api`, are not API operations and have no
tools:

| Route | What it does |
| ----- | ------------ |
| GET `/.well-known/oauth-protected-resource` (also `…/mcp`) | `{resource, authorization_servers, scopes_supported, bearer_methods_supported}`, from the configured origin; public, cacheable an hour |
| GET `/.well-known/oauth-authorization-server` | RFC 8414 metadata, with `client_id_metadata_document_supported` and `authorization_response_iss_parameter_supported` |
| GET `/oauth/authorize` | Fetches the client's metadata, checks the redirect, stores a request for 10 minutes, sets the `koach_oauth` cookie and redirects to `/connect/{id}`. Any refusal goes to `/connect/error?code=client_not_found|redirect_not_listed|unsupported_request|busy`, never to the client. At most 300 requests an hour from everyone (`busy`), checked before any fetch |
| POST `/oauth/token` | Form-encoded. `authorization_code` redeems a code once (60 s; a replay revokes its connection); `refresh_token` rotates both tokens (a replaced refresh token revokes the connection). Within 10 seconds of the first use, a second redemption or refresh is refused without revoking: it ran at once with the first. Body at most 8 KB, each parameter once. Access tokens last an hour, refresh tokens 90 days from last use. Errors are RFC 6749's with fixed descriptions; every answer is `no-store` |

`/mcp` without a credential, or with an unknown, revoked or expired one, is
`401` with `WWW-Authenticate: Bearer resource_metadata="<origin>/.well-known/oauth-protected-resource", scope="mcp"`
(and `error="invalid_token"` when one was sent).

The consent page's routes, on `PERSON_ONLY` with the sign-in rules above, each
bound to the browser that started the request by `koach_oauth`:

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Read a request | GET `/api/oauth/requests/{id}` → `{id, client_name, client_host, redirect_host, loopback, agent_mode, status}` | person, browser only | A read. Another browser is `403 oauth_wrong_browser`; expired is `410 oauth_expired` |
| Connect | POST `/api/oauth/requests/{id}/approve` `{name}` → `{redirect_to}` | person, browser only | Answered once: a second answer is `409 oauth_answered`. `name` is 1 to 60 characters and not "Koach" (`422`). The 11th approval in an hour is `429 too_many_approvals` |
| Cancel | POST `/api/oauth/requests/{id}/deny` → `{redirect_to}` | person, browser only | Answered once, as above; `redirect_to` carries `error=access_denied` |

`POST /api/auth/start` takes `return_to`: `/connect/{uuid}` lands there after
the callback, and anything else lands on Today. `/connect/…` pages are sent with
`Content-Security-Policy: frame-ancestors 'none'` and `X-Frame-Options: DENY`.

## Food: meals, drinks and usual meals (T12)

The same sign-in rules and sources as entries above. A meal and a drink are
entries: `GET /api/entries` returns them with `meal` or `drink` set, and
`DELETE /api/entries/{id}` deletes them. Calories are kcal and protein, carbs and
fat grams, as decimal strings; `null` is unknown, never 0. Fibre, sugar,
saturated fat and sodium (FOOD-2, T45) are named with their unit: `fibre_g`,
`sugar_g` and `saturated_fat_g` in grams and `sodium_mg` in milligrams, in
portions, a meal's totals and usual meals alike, each estimable and copied
with its mark. A drink's `volume`
goes in as `{value, unit}` with `ml` or `fl_oz` and comes out as `volume_ml`.
Food labels are `vegetable`, `fruit`, `whole_grain`, `legume` and
`ultra_processed`.

Every operation here is also a catalog tool, named in the table (ADR 0008): an
agent may record, edit and delete any meal or drink and save, edit and remove
usual meals, as the agent mode allows, with the same sources and marks as entries
above. A tool's create takes no `id`: the built-in agent's comes from its Turn,
an external agent's is its own.

A meal holds portions or totals, never both (FOOD-1). With portions, `totals`
adds them up: `incomplete` names a nutrient only some portions know (shown as
"650+"), and `estimated` one whose sum includes an estimate. A meal recorded
from a usual meal copies its portions and their estimate marks (D5); a usual
meal saved from a meal copies the meal's. Editing either never changes the
other. In an edit, `portions` is the whole list: each names its `id`, a new
`id` adds a portion, a known one sets the fields sent, and one left out is
removed.

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Record a meal | POST `/api/meals` `{id, local_date, local_time?, description?, totals?, portions?, usual_meal_id?}` | person; agents (`record_meal`) | Client-chosen `id`: repeating returns the original, different input is `409 conflict`. Totals with portions, or either with `usual_meal_id`, is `422` |
| Find meals | GET `/api/meals?q=&before=&limit=` → `{entries}` | person; agents (`list_meals`) | A read: the newest `limit` (1–50, default 10) meals dated before `before`, newest first (T82). `q` matches the description or a food, ignoring case |
| Edit a meal | PATCH `/api/meals/{id}` `{local_date?, local_time?, description?, totals?, portions?}` | person; agents (`edit_meal`) | Sets what is given; again changes nothing. The person's value clears its estimate mark |
| Record a drink | POST `/api/drinks` `{id, local_date, local_time?, what?, volume?, calories?}` | person; agents (`record_drink`) | As for a meal |
| Edit a drink | PATCH `/api/drinks/{id}` | person; agents (`edit_drink`) | As for a meal |
| Read usual meals | GET `/api/usual-meals`, GET `/api/usual-meals/{id}` | person; agents (`read_usual_meals`, `read_usual_meal`) | A read |
| Save a usual meal | POST `/api/usual-meals` `{id, name, words?, portions?, from_meal_id?}` | person; agents (`save_usual_meal`) | As for a meal. A name clashing with another, in any case, is `409 conflict` |
| Edit a usual meal | PATCH `/api/usual-meals/{id}` `{name?, words?, portions?}` | person; agents (`edit_usual_meal`) | As for a meal |
| Remove a usual meal | DELETE `/api/usual-meals/{id}` → `204` | person; agents (`delete_usual_meal`) | Again changes nothing; meals recorded from it stay |
| Usual meal offers | GET, PUT `/api/usual-meal-offers` `{back_off_weeks}` | person only, in the browser | Weeks (1 to 104) after Yes or Not now on a usual meal offer before the same foods are offered again; `null` is never. 12 by default. The weekly offer itself is a suggestion run (services/usual_meal_runs.py) |
## Reflections (T45)

The same sign-in rules and sources as entries above. A reflection is an entry:
`GET /api/entries` returns it with `reflection` set, and `DELETE
/api/entries/{id}` deletes it. Only `id` and `local_date` are needed (constitution
1.8): `energy`, `mood`, `soreness`, `stress` and `sleep_quality` are each a whole
number from 1 to 5, and `null` is unknown, never a middling score. `note` is
free text, up to 20,000 characters per request. A day may hold several
reflections. `estimated` names the ratings an agent estimated from the person's
words (D10); the person's value clears its mark. A habit with the `reflections`
matcher counts them (a count, with no parameter).

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Record a reflection | POST `/api/reflections` `{id, local_date, local_time?, energy?, mood?, soreness?, stress?, sleep_quality?, note?}` | person; agents (`record_reflection`) | Client-chosen `id`: repeating returns the original, different input is `409 conflict`. A rating outside 1 to 5 is `422` |
| Edit a reflection | PATCH `/api/reflections/{id}` `{local_date?, local_time?, energy?, mood?, soreness?, stress?, sleep_quality?, note?}` | person; agents (`edit_reflection`) | Sets what is given; `null` clears a value; again changes nothing. Another kind of entry is `409 not_a_reflection` |
| Delete a reflection | DELETE `/api/entries/{id}` → `204` | person; agents (`delete_entry`) | Soft delete; again changes nothing |

## Seasons, goals, systems and habits (T16)

The person's routes, with the sign-in rules above. Agents reach every one of them
through the tool catalog, named in the Tool column, with the agent mode as the
only limit (ADR 0008): Read only refuses every write with `403
agent_mode_read_only`, and in Apply directly an agent may change what the person
set up. The audit log names whoever made each write. A check-in's `source` is
whoever first answered that period; a later answer, by anyone, changes the
answer and keeps the source (constitution 1.4). Nothing here is hard-deleted:
removing a goal, system or habit sets `ended_on` to today on it and everything
live under it (D2).

Goals and systems are peers in a season (T71). A system serves one or more of
its season's goals (`goal_ids`), each habit has one home system, and every goal
has at least one live system: adding a goal names a new `first_system`,
existing `system_ids`, or both, and ending or unlinking the last live system of
a live goal is `409 last_system`. `kind` is stored as `reach` or `keep`; screens
and tools call them **Achievement** and **State**. An achievement counts only
what is logged on or after `started_on`, the day the goal was created, returned
as `counts_from`. A `best_time` goal is an at-most achievement with `distance_m`
in metres and a threshold in seconds: it reads the fastest logged run at least
that long, its time scaled to the distance at the run's average pace.

A goal's threshold goes in with `load_unit` (`kg` or `lb`) when it reads body
weight and comes out in kg; a goal-values threshold is in the goal's own `unit`.
A personal-record goal is an at-least reach goal with `exercise_id` and `reps`;
its threshold is the load, with `load_unit`. The exercise must be one of the
User's, measured by reps, or it is `422 validation_failed` naming `exercise_id`
(T13). A read takes `on`, a day of the periods to show (today by
default): a habit shows when its period's last day is on or after `started_on`
and before `ended_on`, with the target in force on that last day and the
period's check-in answer.

| Operation | Method and path | Tool | Repeat-safe |
| --------- | --------------- | ---- | ----------- |
| List seasons | GET `/api/seasons` → `{seasons}`, each with `as_of` and its `goals`, each `{goal, status}` | `read_seasons` | A read. A goal's status reads as of `as_of`: the season's end date once it has passed, otherwise today (SEA-10, TDD R2 Q14); a goal removed on or before `as_of` is left out |
| Start a season | POST `/api/seasons` `{id, name, starts_on, ends_on?, current?}` | `create_season` | Client `id`; different input is `409 conflict` |
| Read the current season | GET `/api/seasons/current?on=` → `{current}` | `read_current_season` | A read; `current` is `null` without one |
| Read a season | GET `/api/seasons/{id}?on=` | `read_season` | A read |
| Edit a season | PATCH `/api/seasons/{id}` `{name?, starts_on?, ends_on?}` | `edit_season` | Sets what is given |
| Make a season current | POST `/api/seasons/{id}/make-current` | `make_season_current` | Nothing ends and no entry moves (D11); again changes nothing. One current season per User, held by a partial unique index; two at once run one after the other |
| Add a goal | POST `/api/goals` `{id, season_id, title, identity?, started_on?, kind, reads, direction, threshold, threshold_high?, load_unit?, unit?, exercise_id?, reps?, distance_m?, end_date?, first_system?: {id, title, when_where?}, system_ids?}` → `{goal, system}` | `add_goal` | The goal, its new system (`null` with none) and its links in one transaction; a retry returns both. With neither `first_system` nor `system_ids` it is `422` naming `systems`; a system of another season is `422` |
| Edit a goal | PATCH `/api/goals/{id}` `{title?, identity?}` | `edit_goal` | Kind, end date and reading are fixed (SEA-2f): any other field is `422`, and the service refuses a change with `409 goal_fixed` |
| Remove a goal | DELETE `/api/goals/{id}` → the goal | `remove_goal` | Ends it, each system serving only it and their habits today; a system also serving another live goal goes on. Again keeps the earlier date |
| Add a system | POST `/api/systems` `{id, goal_ids, title, when_where?, started_on?}` → the system with `season_id` and `goal_ids` | `add_system` | Client `id`; a repeat returns the original even after its goals were removed. Goals of two seasons are `422`; a removed goal is `409 ended` |
| Edit a system | PATCH `/api/systems/{id}` `{title?, when_where?, goal_ids?}` | `edit_system` | Sets what is given; `goal_ids` replaces the goals it serves. Dropping a goal it is the last live system of is `409 last_system` |
| Remove a system | DELETE `/api/systems/{id}` → the system | `remove_system` | Ends it and its habits today. The last live system of a live goal it serves is `409 last_system`; the goals are locked, so two at once can't both pass |
| Add a habit | POST `/api/habits` `{id, system_id, title, cue?, started_on?, period, measure, matcher?, activity_type?, nutrient?, food_label?, measurement_kind?, target?}` | `add_habit` | Client `id`. A matcher with the wrong parameter is `422` (and the `CHECK` refuses it) |
| Edit a habit | PATCH `/api/habits/{id}` `{title?, cue?, system_id?}` | `edit_habit` | Moving keeps its history; another season's system is `409 system_of_another_season` |
| Remove a habit | DELETE `/api/habits/{id}` → the habit | `remove_habit` | Ends it today; again keeps the date |
| Set a habit target | PUT `/api/habits/{id}/targets/{effective_from}` `{value?, direction?, tolerance?}` | `set_habit_target` | One row per date, so again sets the same value. No value: no target from then. A check-in habit is `409 check_in_has_no_target` |
| Answer a check-in | PUT `/api/habits/{id}/check-ins/{day}` `{id, answer}` | `answer_check_in` | One answer per period: again replaces the answer and keeps the first source. A period that hasn't started, or the habit doesn't run in, is `422` |
| Clear a check-in | DELETE `/api/habits/{id}/check-ins/{day}` → `204` | `clear_check_in` | Unanswered is unknown, never No (SEA-5); again changes nothing |

## Habit progress and recent record (T17)

Read only, worked out from the log on every read and never stored (TDD 7.1,
constitution 1.6). For each habit of the current season that shows in the
periods holding `on` (today by default): `progress`, read against the target in
force on the period's last day, and `record`, one mark per period for the last 7
days or 4 weeks, oldest first (SEA-11). `value` is a decimal string in metric, or
`null` when nothing is known, never 0 (1.1). `estimated` marks a sum with an
estimate in it. `incomplete` means a matching entry lacks the value, and `gaps`
says what, such as `{"meal": 1}`. `state` carries the colour: `not_recorded`
grey; `recorded`, `in_progress` and `not_reached` ink; `reached` and `on_target`
green; `over` honey. A `mark` is `reached`, `recorded` or `not_recorded`, and
`null` for a period the habit doesn't show in. A training habit counts training
sessions, of one activity type when it names one (T13). The read takes the same
queries for any number of habits.

| Operation | Method and path | Tool | Repeat-safe |
| --------- | --------------- | ---- | ----------- |
| Read habit progress | GET `/api/progress?on=` → `{season_id, on, habits}` | `read_progress` | A read; with no current season, `season_id` is `null` and `habits` empty. Each habit carries its `streak` (T87), as `/api/series` reads it |

## Weekly review (T77)

Read only, worked out from the plan and the log on every read and never stored
(constitution 1.6); changes go through the usual operations. For the Monday to
Sunday week holding `week` (this week by default):

- `days`: each day, whether it is an off day, its plan items and its finished
  training sessions. A plan item's `state` is its outcome, or `unrecorded` once
  its date has passed (never skipped, 1.1) and `planned` until then. A workout a
  session fulfils lists the working targets it missed (`misses`), as Finish
  suggests them (T73): `planned` and `actual` in reps, kg, metres, seconds, or
  seconds per km for a pace, with the exercise's name and `load_unit`, and
  `working_set`, its number among the exercise's working sets. Unknown is
  never a miss, and a Replaced plan has none.
- `goals`: the current season's goals live during the week, each with the
  sessions that served it, those with it as their focus, and `ended_on` (an
  ended goal can't be linked any more);
  `unserved_goal_ids` are the goals no session served.
- `habits`: each habit's periods in the week with a `hit`, by the streak rule
  (core refactor plan 4.6): `reached`, `missed` (short of its target, over its
  limit, or answered No), `not_recorded` (a miss, never shown as a failure),
  `recorded` (a value with no target, or one a gap could still change: never a
  miss), `off` (a period wholly on planned off days, skipped), `in_progress`
  (still running; staying under a limit counts only once the period ends) or
  `upcoming`; `null` for a period the habit didn't run in, including a week
  that began before it started. A habit that ended or started within the
  week is included. `hits` out of `judged` counts only reached and missed
  periods.
- `undecided` and `no_goal`: the week's sessions whose goals are still to
  settle, and those marked No goal.

A session in progress is in none of it until Finish (T74).

| Operation | Method and path | Tool | Repeat-safe |
| --------- | --------------- | ---- | ----------- |
| Read the weekly review | GET `/api/weekly-review?week=` → `{start, end, today, season_id, days, goals, unserved_goal_ids, habits, undecided, no_goal}` | `read_weekly_review` | A read; with no current season, `season_id` is `null` and `goals` and `habits` are empty |
| Read every goal's chart | GET `/api/goal-series` → `{series}` | person only (agents read each goal with `read_series`) | Season's one read for its goal cards (T87): each current-season goal's series, as `/api/series?kind=goal` reads it; empty with no current season |
| Read a chart series | GET `/api/series?kind=&goal_id=&exercise_id=&habit_id=&nutrient=&activity_type=&distance_m=&start=&end=` → `{kind, start, end, today, period, unit, title, points, goal_id, goal_kind, threshold, threshold_high, direction, habit_id, habit_period, streak}` | `read_series` | A read from the log (T87). `kind` is `goal`, `exercise_best`, `exercise_e1rm`, `run_pace`, `body_weight`, `nutrient`, `habit` or `sessions`. Values are metric strings in `unit` (a best time charts as its pace, `s_per_km`). A day with no reading has no point, never 0. A goal's series starts at its `started_on`, a habit's at its start; others at the season's start or 84 days back. Only finished sessions count. A habit carries its `streak`: consecutive reached periods, skipping off days, with today counted only once reached; `null` with nothing to reach. A streak reads at most 366 days or 104 weeks back. Each bar's `reached` is judged by the habit's own rule, so an at-most limit reads the right way. An explicit `start` more than 731 days before `end` is refused (422); a default span is cut to the last 731 days |

## Instructions and skills (T30)

The person's own text for agents (TDD 8b, AGT-23, AGT-24). Every agent reads it
through the tool catalog. Agents change it only through an offer the person
applies (T52, TDD R2 6.6, D31): the writes are the tools `edit_instructions`,
`create_skill`, `edit_skill` and `delete_skill`, each on `ALWAYS_OFFERS`, so in
Ask first and Apply directly alike they are drafted, never run, and Read only
refuses them. Their services refuse every agent actor with `403 browser_only`
except one with `offer_id` set, which only applying an offer and drafting's
rolled-back dry run create. Drafting runs each write after the offer's earlier
ones and rolls back, so one offer can create a skill and then edit it; Apply
runs them again, so an edit by hand in between refuses the offer with
`stale_revision`, and a skill name taken since with `skill_exists`. The card shows the drafted Markdown
through `SafeText`, with a skill's name and when to use it. Instructions go
in each Turn's `<person_instructions>` block and the skills that are on in its
`<skills>` block, below Koach's rules, with any spelling of either tag replaced
by `[redacted]`. Neither text is logged or traced; a tool call keeps only what
was read and its ID or revision.

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Read Instructions | GET `/api/agent/instructions` → `{text, revision, updated_at}` | person; agents as `read_instructions` | A read. Empty at revision 0 until the first save |
| Save Instructions | PUT `/api/agent/instructions` `{text, expected_revision}` | person, browser only; agents offer it as `edit_instructions` | Edited from another revision than the stored one is `409 stale_revision`. Saving the stored text changes nothing. At most 20,000 characters |
| List skills | GET `/api/agent/skills` → `{skills}` | person; agents as `list_skills` (only those on, with each `revision`) | A read. By name, without their instructions |
| Read a skill | GET `/api/agent/skills/{id}` | person; agents as `load_skill` (`409 skill_turned_off` for one that is off) | A read |
| Save a skill | POST `/api/agent/skills` `{id, name, when_to_use, instructions, enabled?}` | person, browser only; agents offer it as `create_skill` | Client-chosen `id`: repeating returns the original, other text is `409 conflict`. A live skill's name in any case, also from two saves at once, is `409 skill_exists`. Name ≤ 60, `when_to_use` ≤ 300, instructions ≤ 20,000 characters |
| Edit a skill | PATCH `/api/agent/skills/{id}` `{expected_revision, name?, when_to_use?, instructions?, enabled?}` | person, browser only; agents offer it as `edit_skill` | As for Instructions: another revision is `409 stale_revision`; an edit that changes nothing writes nothing. `enabled: false` turns it off |
| Delete a skill | DELETE `/api/agent/skills/{id}` → `204` | person, browser only; agents offer it as `delete_skill` | Soft; again changes nothing. Its name is free again |

## Goal values and goal status (T18)

A goal value is a dated number in the goal's own `unit`, never converted, and
never an estimate (SEA-2e). A date holds one value per goal: recording on a date
that has one replaces it, and the audit log keeps the old one. A value is refused
for a goal that reads something else (409 `goal_reads_something_else`), for a
removed goal (409 `ended`), and for a date before the goal started or after today
(422 on `on_date`), on recording and editing alike. Each value keeps the `source`
of whoever recorded it; an agent may edit or delete any value as the agent mode
allows (ADR 0008).

Status is worked out on every read as of today, or the day before a removed
goal's `ended_on` (TDD 7.2). `state` is `reached`, `not_yet` or `not_reached_by`
for a reach goal; `holding`, `slipped`, `kept`, `not_kept` or `not_known` for a
keep goal. `value` is the value that decided it (kg for body weight and loads,
seconds for a best time, with `pace_s_per_km`, the goal's unit for goal
values), or `null` when there is none, never 0. An achievement counts only from
the day it was created (T71); `all_time_best` is its best before that too,
shown beside it and never reaching it (`null` for a state).
`estimated` marks a deciding weigh-in that is an estimate. A keep goal adds
`weeks`, its window's last 8 weeks oldest first (`held`, `slipped` or
`not_recorded`), and `weeks_recorded` of `weeks_total`. A personal-record goal
reads the heaviest known load per day in a working set of its exercise with at
least its reps (T13). The read takes the same queries for any number of goals.

| Operation | Method and path | Tool | Repeat-safe |
| --------- | --------------- | ---- | ----------- |
| Read goal status | GET `/api/goal-status` → `{season_id, today, goals}` | `read_goal_status` | A read; with no current season, `season_id` is `null` and `goals` empty |
| List a goal's values | GET `/api/goals/{goal_id}/values` → `{values}`, newest first | `read_goal_values` | A read |
| Record a goal value | POST `/api/goal-values` `{id, goal_id, on_date, value}` | `record_goal_value` | Client-chosen `id`: a repeat returns the original; different input is 409 `conflict` |
| Edit a goal value | PATCH `/api/goal-values/{value_id}` `{on_date?, value?}` | `edit_goal_value` | Sets the given fields; moving onto a date that has a value is 409 `conflict` |
| Delete a goal value | DELETE `/api/goal-values/{value_id}` → 204 | `delete_goal_value` | Deleting again, or another User's ID, does nothing |

## Exercise library and training sessions (T13)

The same sign-in rules and sources as entries above. Every operation here is also
a catalog tool (ADR 0008), named in the table, so an agent can do what the person
can, as the agent mode allows: in Read only every write tool is refused with `403
agent_mode_read_only`. An agent may edit or delete a session the person recorded;
the session keeps the person as its source and the audit log names the agent.

Each User's library starts with 36 seeded exercises in their units (lb for US
units, kg for metric). An exercise has a `load_convention` (`total`, `per_hand`,
`bodyweight_plus`), a `unit` (`lb`, `kg`) and a `measured_by` (`reps`, `time`,
`distance`); a seeded one has a `seed_key`, such as `run` or `ruck`, that a
rename keeps. A ruck is a `ruck` session with one set of the Ruck exercise: its
pack weight as the load, its time and, optionally, its distance; a ruck or a
carry inside a lifting session is a set of its time and load the same way,
its distance optional. Exercises
can't be removed in R1.

A training session is an entry: `GET /api/entries` lists it as
`training_session`, and `DELETE /api/entries/{id}` deletes it with its sets. It
needs only `local_date` and `activity_type` (`strength`, `ride`, `run`, `walk`,
`ruck`, `other`); everything else is optional and `null` is unknown, never 0.
Loads go in as `{value, unit}` with `lb` or `kg` and come out as `load_kg`;
distances go in with `m`, `km`, `mi`, `yd` or `ft` and come out as `distance_m`;
durations are whole seconds. A bodyweight-plus-added set at bodyweight alone
sends a load of 0. A set states at most one of `reps`, `duration_seconds` and
`distance`, the one its exercise is measured by; any other is `422
validation_failed` naming `sets.<position>`. Each set comes back with its
`estimated_one_rep_max_kg` (Epley, working sets of 1 to 10 reps with reps and load
known, none for bodyweight plus added), derived on read.

| Operation | Method and path | Who (tool) | Repeat-safe |
| --------- | --------------- | ---------- | ----------- |
| Read the library | GET `/api/exercises` → `{exercises}` | person; agents (`list_exercises`) | A read, by name |
| Add an exercise | POST `/api/exercises` `{id, name, load_convention, unit, measured_by?}` | person; agents (`add_exercise`) | Client-chosen `id`: repeating returns the original, different input is `409 conflict`. A name already in the library, in any case, is `409 exercise_name_taken` |
| Edit an exercise | PATCH `/api/exercises/{id}` `{name?, load_convention?, unit?, measured_by?}` | person; agents (`edit_exercise`) | Sets what is given. Renaming keeps history. A clashing name is `409 exercise_name_taken`; changing `measured_by` once the exercise has a recorded set or a set target, or a goal reads it, is `409 exercise_measured_by_fixed` |
| Set form cues | PUT `/api/exercises/{id}/form-cues` `{cues}` | person; agents (`set_form_cues`) | Setting the same list again sets the same value. `cues` replaces Koach's cues for the exercise whole, in order; `[]` hides them all and `null` goes back to Koach's. Blank cues are dropped; more than 6, or one over 80 characters, is `422`. Every exercise read carries `form_cues`, the cues that show, and `form_cues_own`, whether they are the person's |
| Set an exercise note | PUT `/api/training-sessions/{id}/exercise-notes/{exercise_id}` `{note}` | person; agents (`set_exercise_note`) | The person's note on one exercise in a session, in progress or finished, at most 4,000 characters; it replaces the one there, and blank or `null` clears it. Returns `{note}` as kept. A session read carries `exercise_notes`; a live workout's `last_time` carries each exercise's `note` from that session. Notes reach the agent as untrusted text and never a push notification |
| Read personal records | GET `/api/exercises/{id}/records` → `{exercise, records}` | person; agents (`read_exercise_records`) | A read. Records are `estimated_one_rep_max`, `reps` (heaviest load for at least 1, 3, 5, 8, 10), `sets` (heaviest load at which every working set of a session reached N reps), `longest` and `load_for` (time or distance exercises). Warm-ups and unknown values never count |
| Read sessions | GET `/api/training-sessions?from=&to=&before=&limit=&activity_type=&exercise_id=&exercise=` → `{training_sessions}` | person; agents (`list_training_sessions`) | A read of finished sessions. With `from` and `to` (inclusive, at most a year apart), oldest first. Without them, the newest `limit` (1–50, default 10) dated before `before`, newest first (T82); `from`/`to` with `before` or `limit` is `422`. `exercise` matches an exercise name, ignoring case |
| Read a session | GET `/api/training-sessions/{id}` | person; agents (`read_training_session`) | A read; another User's or a deleted one is `404` |
| Record a session | POST `/api/training-sessions` `{id, local_date, activity_type, local_time?, duration_seconds?, distance?, effort?, note?, sets?, splits?, fulfils?, fulfils_outcome?}` | person; agents (`record_training_session`) | Client-chosen `id`: repeating returns the original, different input or sets is `409 conflict`. `fulfils` records the outcome in the same write (T15) |
| Edit a session | PATCH `/api/training-sessions/{id}` `{local_date?, local_time?, activity_type?, duration_seconds?, distance?, effort?, note?, sets?, splits?}` | person; agents (`edit_training_session`) | Sets what is given; `null` clears a value. `sets` and `splits` are each the whole list and replace it (`splits: []` clears them); sending the same list again changes nothing. The person's value clears its estimate mark |
| Delete a session | DELETE `/api/entries/{id}` → `204` | person; agents (`delete_entry`) | Soft delete; again changes nothing |
| Set a session's goals | PUT `/api/entries/{id}/goals` `{goal_ids?, focus_goal_id?, none?}` → `{entry_id, goal_links, goals}` | person; agents (`set_entry_goals`) | Replaces its links; the same again changes nothing. See below |

### Session → goal links and focus (T72)

A session (any entry, in the model) links to the goals it served, with at most
one **focus**. `goal_links` says whether that is settled: `undecided` (the
default, and every entry recorded before T72), `linked`, or `none`, the
person's explicit **No goal**. Unknown is never no. Each link in `goals` has
`goal_id`, `is_focus` and `source`: `plan`, `inferred`, `person` or `agent`.
Session reads and writes return `goal_links` and `goals`, the focus first. A
goal's reading never depends on a link: best and gap are read from the log.

- **Defaults on record:** a new session links the goals of the planned workout
  it fulfils, with its focus (`plan`), and achievement goals it can move
  (`inferred`): a personal-record goal whose exercise has a working set in it,
  or a best-time goal a run with a known time and at least that long could
  time, among goals started by the session's date and not removed. A plan the
  session replaced lends it no goals. **State goals are never linked automatically**, a
  plan's included. With nothing to link it stays `undecided`; edits never
  relink.
- **PUT** replaces the links. `focus_goal_id` counts toward too, listed first;
  `none: true` takes no goals (with goals, `422`); no goals and no `none` is
  `undecided` again. A goal that is not the User's, or removed, is `422`
  naming `goal_ids` or `focus_goal_id`; another User's entry is `404`.

## Workout templates and set targets (T14)

The same sign-in rules as above. Every operation is a catalog tool (ADR 0008),
named in the table; in Read only each write tool is refused with `403
agent_mode_read_only`. An agent may change or remove a template the person made,
and the audit log names it. Templates hold intentions, not records, so they have
no source and no estimate marks.

A template has a `name`, an `activity_type` and, in order, `exercises`, each an
`exercise_id` from the library with its `sets`, the set targets in order. A set
target has a `set_type` (`warm_up`, `working`), its amount by how the exercise is
measured, an optional `load` and optional `rest_seconds`:
- reps: exact as `reps_min` = `reps_max`, a range as `reps_min` < `reps_max`, or
  `amrap: true` (as many as possible) with `reps_min` as an optional floor;
- a time exercise states `duration_seconds`, a distance exercise `distance`
  (`{value, unit}`, out as `distance_m`) or, for a timed segment, `duration_seconds`
  instead, never both (T73).

A distance target may carry a `pace` range, `{min_seconds, max_seconds, unit}`
with the faster first (stored and read per km as `pace_min_s_per_km` and
`pace_max_s_per_km`), and any target a `label`: `warm_up`, `rep`, `jog` or
`cool_down` (T73). Each target read back carries its `id`, which a
recorded set names in `set_target_id`.
A load goes in as `{value, unit}` and comes out as `load_kind: "absolute"` with
`load_kg`; no load is `load_kind: null`. A percentage goes in as `load_percent`
(above 0, at most 100; T47, TRN-7) and comes out as `load_kind: "percent"` with
`resolved` (see Training maxes below); `load` and `load_percent` together, a
percentage on an exercise not measured by reps, or one on a bodyweight-plus
exercise, is `422` (Q16 default, awaiting Matt). A target that doesn't fit its exercise is `422 validation_failed`
naming `exercises.<i>.sets.<j>`; an exercise not in the library names
`exercises.<i>.exercise_id`.

Planning a workout copies a template's targets (T15), so editing or removing a
template never changes a workout already planned from it (TRN-4).

| Operation | Method and path | Who (tool) | Repeat-safe |
| --------- | --------------- | ---------- | ----------- |
| Read templates | GET `/api/templates` → `{templates}` | person; agents (`list_templates`) | A read, by name, each with its whole list |
| Read a template | GET `/api/templates/{id}` | person; agents (`read_template`) | A read; another User's or a removed one is `404` |
| Create a template | POST `/api/templates` `{id, name, activity_type, exercises?, focus_goal_id?, goal_ids?}` | person; agents (`create_template`) | Client-chosen `id`: repeating returns the original, different input or targets is `409 conflict` |
| Edit a template | PATCH `/api/templates/{id}` `{name?, activity_type?, exercises?, focus_goal_id?, goal_ids?}` | person; agents (`edit_template`) | Sets what is given. `exercises` is the whole list and replaces it; the same list again changes no row. `goal_ids` replaces the goals it counts toward (a list without the focus drops it); `focus_goal_id: null` clears the focus (T72). Of two overlapping saves the later is `409 conflict`, and its retry replaces the list again |
| Remove a template | DELETE `/api/templates/{id}` → `204` | person; agents (`remove_template`) | Soft delete; again changes nothing |

## Training maxes and percentage loads (T47)

The same sign-in rules as above; every operation is a catalog tool (ADR 0008),
and in Read only each write tool is refused with `403 agent_mode_read_only`. A
training max is the person's own number for an exercise measured by reps, from
a date, in kg exactly; never an estimate, so it has no estimate mark
(constitution 1.6). An agent sets one only at the person's request. Another
User's exercise, or one not measured by reps, is `404` or `422`. Once an
exercise has a training max, its `measured_by` is fixed (`409
exercise_measured_by_fixed`).

Every read of a template or plan item resolves each percentage set target into
`resolved: {basis, basis_kg, load_kg}`, exact, in kg (TRN-7): for a workout
dated `d`, the training max latest on or before `d`; else the best estimated
one-rep max from working sets on the 56 days before `min(d, today)`; else every
field `null` ("75% of 1RM, no recent sets"). A template resolves as of today.
Nothing resolved is stored, so a later training max never changes an earlier
workout (1.7). The browser rounds for display to 5 lb or 2.5 kg (Q7 default,
awaiting Matt).

| Operation | Method and path | Who (tool) | Repeat-safe |
| --------- | --------------- | ---------- | ----------- |
| Read training maxes | GET `/api/exercises/{id}/training-maxes` → `{exercise_id, training_maxes}` | person; agents (`read_training_maxes`) | A read, by date |
| Set a training max | PUT `/api/exercises/{id}/training-maxes/{effective_from}` `{load}` | person; agents (`set_training_max`) | Replaces that date's; the same value again writes nothing and adds no audit row |
| Clear a training max | DELETE `/api/exercises/{id}/training-maxes/{effective_from}` → `204` | person; agents (`clear_training_max`) | Soft delete; again changes nothing |

## Today (T22)

Today adds no operation. It reads the profile, `/api/seasons/current` and
`/api/progress` for today, and today's `/api/entries` and
`/api/training-sessions`, each once, plus `/api/usual-meals` for the Food card and
the morning breakfast suggestion. `GET /api/usual-meals` (and `read_usual_meals`) also returns
`usual_breakfast_id`: the live usual meal recorded most often in meals timed before
11:00, the one recorded latest on a tie, or `null` with none (UI-10). Untimed
meals don't count. It is one grouped query, however long the log.

## Plan items and outcomes (T15)

A plan item is an intention on a local date: a planned workout or planned rest
(PLAN-1, PLAN-7). A planned workout has a `name`, an `activity_type`, the
`template_id` it was planned from (or `null`) and its own `exercises`, in the
shape of a template's. Planning from a template copies its activity type and
targets, and its name unless one is given; later template edits leave the plan
alone. Planned rest is the plan item alone, one per date, and is not the same as
a date with nothing planned.

An `outcome` is `done`, `partly_done`, `skipped` (with an optional `reason`) or
`replaced`, with its `source` and `agent_id`; `null` means unrecorded, never
skipped. `entry_id` links the training session that fulfils or replaced it,
with that session's `entry_local_date`, which may differ from the plan's
(PLAN-6). Planned rest is done with no entry; training on it means it was
replaced. A skip links no entry; a replacement must. Anything else is `422
validation_failed`. Deleting the linked entry clears the outcome (PLAN-5);
clearing an outcome leaves its entry in the log. Recording never changes what a
plan item intended: a plan item with an outcome can't be revised or removed
(`409 plan_item_recorded`) until its outcome is cleared.

### Recording from the plan (T73)

POST `/api/planned-workouts/{id}/record` records a session from the plan's
sets: each set target becomes a recorded set naming it in `set_target_id`, with
the plan's exact reps, load (a percentage resolved for that day's training max),
time or distance. Only `changes` differ: `{exercise_id, set?, reps?, load?,
duration_seconds?, distance?, remove?}`, where `set` counts that exercise's
planned sets from 1 and no `set` adds one. A value the plan leaves open, such
as a 4–6 rep range or AMRAP, stays unknown unless a change says it. `{id}` may
be `auto` with `local_date` and `activity_type`, which picks the day's one
unrecorded planned workout; none or several is `404 plan_item_not_found`, its
error naming the choices. The response is `{session, plan_item, sets,
suggested_outcome, misses}`: each set says which values came `from_plan`, were
`changed`, `stated` or stay `unknown`, and `misses` lists the working targets
not met. `outcome` left out records the suggested one (Done, or Partly done
after a miss); the person confirms it in Finish. A run's distance and time are
its segments' sums unless given, else its splits'. Repeating with the same
entry `id` returns the same session.

**Splits.** Recording a session from its plan, recording one and editing one
take `splits`: a run's splits in order, each `{duration_seconds, distance:
{value, unit}}`, both known and above 0. They are mile splits for now, the last
often shorter (the 0.2 mi left over). Each split keeps its own distance, so
800 m splits need no API change. Sessions read back `splits` as
`{duration_seconds, distance_m}`. A strength session with splits is `422`. A
**steady run**, whose plan's one target is a rep with a pace range, is judged
by its splits: it misses its pace when any split but a shorter last one ran
slower than the range, and that miss names the split (`split`, from 1) though
the average is on pace. Its splits also make its pace known for run progression
(T85) when the rep's own time was left out. A plan with warm-up, jog or
cool-down segments is judged by each rep's own time, as before.

### Live workouts (T74)

A workout can be recorded as it happens. POST
`/api/planned-workouts/{id or auto}/start` `{id, local_date?, activity_type?,
local_time?}` (or POST `/api/training-sessions/start` `{id, local_date,
activity_type, local_time?}` for one no plan holds) records a training session
**in progress**: `started_at` set, `finished_at` null, no sets. It lives on the
server, so GET `/api/training-sessions/in-progress` → `{workout}` resumes it on
any device; `workout` is null with none. A person has one in progress at a
time: another start is `409 workout_in_progress`, naming it.

Each tick is PUT `/api/training-sessions/{id}/sets/{set_id}` with one set
(`RecordedSetIn` plus an optional `position`), under the client's own `set_id`:
the same again records it once, other values edit it in place, and DELETE
unticks it. Pre-filled values are never stored: the live read returns the plan
as it reads now, each ticked set against it (`sets`, `suggested_outcome`,
`misses`, as recording from the plan does), `last_time` (each exercise's sets
in its newest finished session) and, in `session.goals`, the Counts toward that
Finish links unless told otherwise.

POST `/api/training-sessions/{id}/finish` `{outcome?, effort?, note?, goals?}`
sets `finished_at`, the duration from the clock unless known, the plan item's
outcome (the suggested one unless given; nothing when the plan was recorded
meanwhile), its goals (`{goal_ids, focus_goal_id}` or `{none: true}`; the
defaults when left out) and queues the progression suggestion, in one
transaction. Finishing again returns it. A finished session takes no ticks
(`409 workout_finished`); change it with PATCH as any session.

**Until Finish, no reader of the log sees it:** `GET /api/entries`, `GET
/api/training-sessions`, habit progress, personal records, goal status and
readings, and the agent's reads all leave it out. Delete it with DELETE
`/api/entries/{id}` to discard it.

One-tap Done on a planned workout is POST `/api/training-sessions` with
`fulfils: <plan item id>` and only the plan's activity type (D13), so the session
and its outcome are one write, and repeating it with the same entry `id` returns
both. `fulfils_outcome` (`done`, `partly_done`, `replaced`) records another
outcome; a plan item that already has one is `409 plan_item_recorded`. Every
recorded session's response carries `replace_rest_offer`: the ID of unrecorded
planned rest on its date, or `null`. Koach offers "Planned rest: mark as
replaced?", and only the person's tap (PUT outcome `replaced` with the session's
`entry_id`) records it (PLAN-11).

| Operation | Method and path | Who (tool) | Repeat-safe |
| --------- | --------------- | ---------- | ----------- |
| Read plan items | GET `/api/plan-items?from&to` → `{plan_items}` | person; agents (`list_plan_items`) | A read, by date, at most a year; each with its targets and outcome, in a fixed number of queries |
| Read a plan item | GET `/api/plan-items/{id}` | person; agents (`read_plan_item`) | A read; another User's or a removed one is `404` |
| Plan a workout | POST `/api/planned-workouts` `{id, local_date, local_time?, template_id?, name?, activity_type?, exercises?, focus_goal_id?, goal_ids?}` | person; agents (`plan_workout`) | Client-chosen `id`: repeating returns the original, even after its template changed; other input is `409 conflict`. From a template it copies the template's live goals and focus unless given (T72) |
| Revise a planned workout | PATCH `/api/planned-workouts/{id}` `{local_date?, local_time?, name?, activity_type?, exercises?, focus_goal_id?, goal_ids?}` | person; agents (`revise_planned_workout`) | Sets what is given; `exercises` replaces the whole list, and the same list changes no row. `goal_ids` and `focus_goal_id` as for a template (T72). `409 plan_item_recorded` once it has an outcome |
| Plan rest | POST `/api/planned-rest` `{id, local_date}` | person; agents (`plan_rest`) | Client-chosen `id`; a date already resting returns that rest |
| Remove a plan item | DELETE `/api/plan-items/{id}` → `204` | person; agents (`remove_plan_item`) | Soft delete; again changes nothing. `409 plan_item_recorded` with an outcome |
| Record an outcome | PUT `/api/plan-items/{id}/outcome` `{outcome, reason?, entry_id?}` | person; agents (`record_outcome`) | The same outcome again changes nothing; another replaces it. Two at once leave one current outcome |
| Clear an outcome | DELETE `/api/plan-items/{id}/outcome` | person; agents (`clear_outcome`) | Again changes nothing |

## Calorie target (T44)

Maintenance calories and the suggested calorie target, worked out on every read
from the profile and the latest weigh-in, never stored (R2 TDD 5.1, D28). Resting
energy is Mifflin–St Jeor; maintenance is it × the activity factor, rounded to 50
kcal halves up; the target is maintenance + the calorie aim, rounded to 50 again.
A missing input is named in `missing` with its line ("A weight is needed"), and
nothing it needs is estimated. `estimated` marks a result read from an estimated
weigh-in.

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Read the calculation | GET `/api/calorie-target` → `{inputs, missing, resting_kcal, maintenance_exact_kcal, maintenance_kcal, target_kcal, estimated, habits}` | person; agents (`read_calorie_target`) | A read; `habits` are the current season's live day habits that sum calories, each with its target in force today |
| Adopt the target | POST `/api/calorie-target/adopt` `{habit_id}` → `{target, calorie_target}` | person; agents (`adopt_calorie_target`) | Worked out again on the server; sets the habit's target from today, keeping the direction and tolerance in force, or "about" ± 150 kcal with none (Q6 default). Again the same day sets the same row and writes nothing. `409 not_a_calorie_habit` for any other habit; `409 calorie_target_unavailable` without a calorie aim or with an input missing |

## Home city and the forecast (T63)

From Open-Meteo, called only from the server (R4 TDD 6, ADR 0013): a search
sends the text typed; a forecast sends the home city's coordinates, rounded to
0.01°, and the profile's time zone, and nothing else. The home city is set on
the profile (`PATCH /api/profile {home_place}`). Forecasts are cached by place
for 3 hours, shared between Users in one city, and hold no User ID. Show
`attribution` wherever a forecast shows (CC BY 4.0).

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Search places | GET `/api/places?q=` → `{places: [{id, name, area}]}` | person; agents (`search_places`) | A read; `q` is 2 to 60 characters; at most 5 places; `502 weather_unavailable` when the provider cannot be reached |
| Read the forecast | GET `/api/weather?days=` → `{place, fetched_at, attribution, days, units}` | person; agents (`read_weather`) | A read; `days` 1 to 7 (default 7) from today in the profile's time zone, each `{date, summary, high, low, rain, rain_chance, wind, gusts, hours: [{time, rain_chance, temperature, summary}]}` in the person's units (`units`: °C, mm, km/h or °F, in, mph). A day or value the provider left out is `null`, never 0. `409 home_location_needed` without a home city; `502 weather_unavailable` with the provider down, a timeout or an unreadable reply, unless a forecast younger than 12 hours is cached, which is served instead |

## Reminders (T79)

Browser only, with the sign-in rules above, and on `PERSON_ONLY`: a Device
belongs to the browser that allowed Notifications, and the times are the
person's (ADR 0018). The services refuse any agent actor (`403 browser_only`).
Reminders go over Web Push: a tick every 5 minutes sends each one, at most once
a day, from its time to 2 hours after, and only when something is missing.

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Read reminders | GET `/api/reminders` → `{workout_at, logging_at, vapid_public_key}` | person, browser only | A read. Times are local `HH:MM:SS` in the profile's zone; `null` is off, every profile's start. `vapid_public_key` is the key a browser subscribes with, `null` when the server has no `VAPID_PRIVATE_KEY` and sends nothing |
| Set reminders | PUT `/api/reminders` `{workout_at, logging_at}` → as read | person, browser only | Both times, whole minutes; `null` turns one off. The same times again write nothing |
| Register this Device | POST `/api/push-devices` `{endpoint, keys: {p256dh, auth}}` → `{id}` | person, browser only | A `PushSubscription.toJSON()`. Registering an endpoint again refreshes its keys. It moves to another person only with the same keys (the same browser, signed in as them); other keys are `409 conflict`. A person keeps their 10 most recently seen Devices. `422 push_endpoint_not_allowed` unless HTTPS on Apple's, Google's, Mozilla's or Microsoft's push service; `422 validation_failed` for keys that aren't a P-256 point and a 16-byte secret |
| Forget a Device | DELETE `/api/push-devices/{device_id}` → 204 | person, browser only | One already gone, or another person's, changes nothing. A push service's 404 or 410 deletes it too |

## Report (issue #34)

Browser only, with the sign-in rules above, and on `PERSON_ONLY`: the services
refuse any agent actor (`403 browser_only`). A Report is the person's own data
(ADR 0022): only they list it, and nothing leaves Koach.

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| File a report | POST `/api/reports` `{id, note, screen, route}` → `201 {id, note, screen, route, created_at}` | person, browser only | `id` is client-chosen: the same body again returns the original, other input is `409 conflict`. `note` is one line of 1 to 280 characters; `screen` is a screen's name such as `You › Reminders` and `route` a route template such as `/week/log`, both without digits; any other field is `422` |
| List reports | GET `/api/reports` → `{reports: [...]}` | person, browser only | A read: the caller's latest 200, newest first |

## Off days (T42)

An off day is a local date the person sets aside from the season (PLAN-8 to
PLAN-10, TDD R2 5.2). Day habits read `off` in `/api/progress` and are not
judged, and their recent record marks the date `off`; week habits count
entries recorded on it against an unchanged target, and a week of a day total
has no gap for it. Nothing can be planned on an off day: planning a workout or
rest on it, or moving a workout to it, is `409 off_day`.

Setting one on a date with plans is a confirmation (TDD R2 5.7): the preview
lists the date's unrecorded plan items, planned rest included, and returns
their IDs as `basis`; the set sends that back as `remove_plan_item_ids`, and
removes them with the off day in one transaction. Plan items with outcomes
stay. When the date's unrecorded plan items are no longer exactly those, the
set is `409 changed_since_listed`, with the current IDs as `details` (field
`basis`), and nothing changes. Setting an off day and planning on its date at
once never both succeed (an advisory lock per User and date, D26).

**Weekly off days** are weekdays (1 = Monday, 7 = Sunday) that are off days
every week, from the day they are set until they are changed; earlier dates
keep the weekdays that applied then. They behave as an off day everywhere, and
`/api/off-days` lists each with `weekly: true`. Setting them is the same
confirmation, over every coming date they make off: the preview lists those
dates' unrecorded plan items, each line dated. A date's own setting beats the
weekdays: clearing a weekly off day makes that one date ordinary (to train on
a Sunday anyway), and setting it off again lets the weekdays apply there
again. Changing the weekdays waits for planning on any date, and planning for
it, so no plan lands on a date they are making off.

| Operation | Method and path | Who | Repeat-safety |
|---|---|---|---|
| Read weekly off days | GET `/api/off-days/weekly` → `{weekdays, set_at}` | person; agents (`read_weekly_off_days`) | A read; none set is `weekdays: []`, `set_at: null` |
| Preview weekly off days | GET `/api/off-days/weekly/preview?weekdays` → `{weekdays, lines, count, basis}` | person; agents (`preview_weekly_off_days`) | A read |
| Set weekly off days | PUT `/api/off-days/weekly` `{weekdays, remove_plan_item_ids}` → as read | person; agents (`set_weekly_off_days`; in an offer, `remove_plan_item_ids` may be left out, D39) | They replace the weekdays set before; `[]` clears them. The same weekdays again write nothing |
| Read off days | GET `/api/off-days?from&to` → `{off_days: [{on_date, set_at, weekly}]}` | person; agents (`read_off_days`) | A read, by date, at most a year |
| Preview an off day | GET `/api/off-days/{date}/preview` → `{on_date, off_day, lines, count, basis}` | person; agents (`preview_off_day`) | A read; `off_day` is set when the date already is one |
| Set an off day | PUT `/api/off-days/{date}` `{remove_plan_item_ids}` | person; agents (`set_off_day`; in an offer, `remove_plan_item_ids` may be left out: drafting fills in what the preview lists, D39) | A date already off returns that off day and removes nothing; two at once leave one |
| Clear an off day | DELETE `/api/off-days/{date}` → `204` | person; agents (`clear_off_day`) | Again changes nothing; nothing removed comes back. On a weekly off day it stores the date as ordinary |

## Programs and "this and later weeks" (T48)

A program is a sequence of workout templates by week and weekday (1 = Monday),
1 to 52 weeks, optionally in a system (TDD R2 5.5, PROP-1). There is no
program editor by hand: programs arrive as offers, and the person reads and
starts them. A save sends the whole slot list, and a day's slots keep the
order given. Editing or removing a program never changes workouts already
planned from it; removed, it leaves the list, and its workouts stay, still
marked with it (Q17 default). Plan items a run planned read
`workout.program: {program_run_id, program_id, name, week}`.

Starting a program is a run, so a program can start again, and a
confirmation (TDD R2 5.7). The preview lists each workout it would plan, its
slot IDs as `basis`, and `left_out`: week 1 is the start date's
Monday-to-Sunday week, so its slots before the start date are left out (Q10
default), and so is a slot on an off day (Q11 default) or one whose template
was removed. The start sends `basis` back as `slots`; a different list is
`409 changed_since_listed` and nothing is planned. Each workout copies its
template's targets, and its ID is derived from the run and its slot.

"This and later weeks" (PROP-2) starts from an unrecorded workout a run
planned: the preview lists the same run's unrecorded workouts of the same
template from its week on, it first. The edit replaces each one's whole list;
one that gained an outcome since is `409 changed_since_listed`, and nothing
changes (constitution 1.2). A workout no run planned is `409 not_in_program`.

| Operation | Method and path | Who | Repeat-safety |
|---|---|---|---|
| Read programs | GET `/api/programs` → `{programs}` | person; agents (`read_programs`) | A read, by name |
| Read a program | GET `/api/programs/{id}` | person; agents (`read_program`) | A read |
| Create a program | POST `/api/programs` `{id, name, weeks, system_id, slots}` | person; agents (`create_program`) | Same ID and input returns the original; other input is `409 conflict` |
| Edit a program | PATCH `/api/programs/{id}` `{name, system_id, weeks, slots}` | person; agents (`edit_program`) | `slots` replaces the list; the same list again changes nothing |
| Remove a program | DELETE `/api/programs/{id}` → `204` | person; agents (`remove_program`) | Again changes nothing; its workouts stay |
| Preview a start | GET `/api/programs/{id}/start-preview?starts_on` → `{program_id, starts_on, lines, count, basis, left_out}` | person; agents (`preview_program_start`) | A read |
| Start a program | POST `/api/program-runs` `{id, program_id, starts_on, slots}` → `{id, program_id, starts_on, planned}` | person; agents (`start_program`; in an offer, `slots` may be left out: drafting fills in what the preview lists, D39) | The same run ID returns the run and plans nothing new |
| Preview later weeks | GET `/api/planned-workouts/{id}/later-weeks` → `{plan_item_id, lines, count, basis}` | person; agents (`preview_later_weeks`) | A read |
| Record from the plan | POST `/api/planned-workouts/{id or auto}/record` `{id, changes?, outcome?, local_date?, activity_type?, local_time?, duration_seconds?, distance?, effort?, note?}` → `{session, plan_item, sets, suggested_outcome, misses}` | person; agents (`record_session_from_plan`) | Client-chosen `id`: repeating returns the original. `409 plan_item_recorded` once the plan item has another outcome (T73) |
| Start a planned workout live | POST `/api/planned-workouts/{id or auto}/start` `{id, local_date?, activity_type?, local_time?}` → `{session, plan_item, sets, suggested_outcome, misses, last_time, fulfilled}` | person; agents (`start_workout`) | Client-chosen `id`: repeating returns it. `409 workout_in_progress` while another is; `409 plan_item_recorded` once the plan has an outcome (T74) |
| Start an unplanned workout | POST `/api/training-sessions/start` `{id, local_date, activity_type, local_time?}` | person; agents (`start_unplanned_workout`) | As above (T74) |
| Read the workout in progress | GET `/api/training-sessions/in-progress` → `{workout}` | person; agents (`read_workout_in_progress`) | A read; `workout` null with none |
| Tick a set | PUT `/api/training-sessions/{id}/sets/{set_id}` `{exercise_id, set_type?, reps?, duration_seconds?, distance?, load?, effort?, set_target_id?, position?}` → the set | person; agents (`record_set`) | The same again records once; other values edit it. `409 workout_finished` once finished |
| Untick a set | DELETE `/api/training-sessions/{id}/sets/{set_id}` → `204` | person; agents (`remove_set`) | Again changes nothing |
| Finish a workout | POST `/api/training-sessions/{id}/finish` `{outcome?, effort?, note?, goals?}` → as start | person; agents (`finish_workout`) | Finishing again returns it as finished |
| Change later weeks | PUT `/api/planned-workouts/{id}/later-weeks` `{exercises, planned_workout_ids}` → `{plan_items}` | person; agents (`edit_later_weeks`; in an offer, `planned_workout_ids` may be left out, D39) | The same list again changes nothing |

## Progression rules (T50)

A progression rule is the person's words for how to progress (TRN-9, SEA-9,
D30), at most 1,000 characters, on exactly one `scope`: `{activity_type}`
(kept across seasons), `{system_id}` (for that system's season), or
`{workout_exercise_id}`, an exercise in a template, the `id` a template read
gives each of its `exercises`. A scope has one live rule. Two scopes or none
is `422`, and so is an exercise in a planned workout: a planned workout reads
the rule on its template's exercise. Saving a template's list moves each rule
to the new row for its exercise (the first time the exercise appears to the
first, the second to the second); a rule whose exercise leaves the list, or
whose template is removed, is removed with it. The agent follows a rule's text
and names it (AGT-15); there is no rules engine. Every operation is a catalog
tool (ADR 0008); in Read only each write tool is refused with `403
agent_mode_read_only`, and in Ask first it is drafted into an offer.

A rule comes out as `{id, scope: {kind, activity_type, system_id,
workout_exercise_id, template_id, exercise_id}, text, created_at}`, where
`kind` is `activity_type`, `system` or `template_exercise`, and the last two
are the template and exercise of a template exercise's rule.

For a session, each exercise it recorded, in order, gets the most specific
rule that fits: the rule on that exercise in the template of the planned
workout the session fulfils; else the rule on the system of that workout's
program; else the rule on the session's activity type; else `null`.

| Operation | Method and path | Who (tool) | Repeat-safe |
| --------- | --------------- | ---------- | ----------- |
| Read rules | GET `/api/progression-rules` → `{rules}` | person; agents (`read_progression_rules`) | A read, oldest first |
| Set a rule | PUT `/api/progression-rules` `{id, scope, text}` | person; agents (`set_progression_rule`) | Sets the scope's rule: a new one takes `id`; one the scope already has keeps its ID and takes the text. The same text again writes nothing and adds no audit row. An `id` already used for another rule is `409 conflict` |
| Remove a rule | DELETE `/api/progression-rules/{id}` → `204` | person; agents (`remove_progression_rule`) | Soft delete; again changes nothing |
| Rules for a session | GET `/api/training-sessions/{id}/progression-rules` → `{session_id, activity_type, planned_workout_id, exercises: [{exercise_id, rule}]}` | person; agents (`read_rules_for_session`) | A read; another User's session is `404` |

## Offers (T40)

An offer is an agent Turn's writes waiting for the person (TDD R2 6, ADR 0009).
In Ask first every agent write is drafted into its Turn's one offer instead of
run; in Apply directly an agent offers what it starts on its own with
`offer_changes`. Read only refuses both. Drafting stores only the offer and the
tool call: each write's tool, validated input and the ID it would create, and
a line the server writes in the person's terms ("Steps today: 8,000"); the
model gives only the title. A write is drafted after a rolled-back dry run on
top of the offer's earlier writes, and never if it touches a plan item with an
outcome (`409 offer_touches_recorded_outcome`). An offer holds at most 50
writes (`409 offer_too_large`). It is `drafting` while its Turn runs, `open`
when the Turn is done, and `dropped`, never shown, when the Turn fails.

Each tool call that drafted carries `offer_id`, its reply is `{offered: true,
offer_id, position, line, created_id}`, and the conversation shows the offer at
its Turn (`turns[].offer`). Over MCP (R3, ADR 0012) an external agent's offer is drafted whole in one
call on a Turn of its own: `offer_changes` with an `id`, `title` and `message`,
and in Ask first each plain write as an offer of one write. Offers carry an
`input_digest` so a retry returns the offer it made; an agent leaves at most 20
open (`409 too_many_open_offers`), and revoking it closes them (docs/mcp.md).

| Operation | Method and path | Who (tool) | Repeat-safe |
| --------- | --------------- | ---------- | ----------- |
| Read offers | GET `/api/offers?status=&limit=` → `{offers}` | person; agents (`read_offers`) | A read, newest first: `open`, `applied`, `declined` or `refused`, each with its `lines`, `counts` by noun, title and Turn, and, for the person, its `agent_name` (Koach or the key or connection's name) and `disconnected`, true for one declined because its agent was revoked. Never a dropped or drafting one |
| Read an offer | GET `/api/offers/{id}` | person; agents (`read_offer`) | A read; a dropped one or another User's is `404` |
| Offer changes | POST `/api/offers` `{title?, writes: [{tool, arguments}]}` | agents only (`offer_changes`, `AGENT_ONLY`) | Drafts into the Turn's offer; a refused write drafts nothing from the call. There is no line field. The person's browser gets `403 agents_only`: they make the change directly |
| Apply | POST `/api/offers/{id}/apply` → `{offer, replace_rest_offer}` | person, browser only | Every write, in one transaction, as the offering agent with the offer on the audit rows; any refusal applies none and marks it `refused` with `refused_position`, `refused_code` and `refused_line`. Again, or at once from two devices, returns it applied, once. Declined or refused is `409 offer_closed`. Works in every agent mode |
| Not now | POST `/api/offers/{id}/decline` | person, browser only | Changes only the offer; again returns it. Applied or refused is `409 offer_closed` |

## Endpoints

Add API endpoint documentation here as you build out the service.
