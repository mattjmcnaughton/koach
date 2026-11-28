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
API keys work only at `/mcp` (D15). Every write must send Koach's own `Origin`
(`403 foreign_origin` otherwise) and a JSON body (`415 unsupported_media_type`
otherwise).

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Start signing in | POST `/api/auth/start` `{time_zone, language, switch}` → `{url}` | anyone, browser only | Each call starts a new sign-in; the page sends the browser to `url`. An unknown time zone is `400 time_zone` |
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
(`403 browser_session_required`), Koach's own `Origin` and JSON bodies. The services
also refuse any actor that is not the person on the web (`403 browser_only`), so no
agent credential can change the profile or delete the User (constitution 4.1).

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Read the profile | GET `/api/profile` → `{time_zone, units}` | person, browser only | A read |
| Change the profile | PATCH `/api/profile` `{time_zone?, units?}` → `{time_zone, units}` | person, browser only | Sets the values given; setting them again writes nothing. A zone `zoneinfo` does not know, or units other than `metric` and `us`, is `422 validation_failed`. No entry's date moves |
| Delete all my data | POST `/api/delete-all-my-data` → `{logout_url}` | person, browser only | Removes the User and, by cascade, every row of theirs, the audit log and every Sign-in; then the browser goes to `logout_url`. Again: `401 not_signed_in`, nothing changes |

## Model key (T19a)

The signed-in User's OpenRouter key (ADR 0007), with the sign-in rules above:
browser only, so API keys, MCP and agents get `403 browser_session_required`.
The key is accepted once and never returned. Responses are
`{source, hint, limit_usd, limit_reset}`: `source` is `own`, `provisioned` or
`null`, `hint` the last four characters, and a provisioned key's limit in US
dollars per `daily`, `weekly` or `monthly` period (`null`: in all).

| Operation | Method and path | Who | Repeat-safe |
| --------- | --------------- | --- | ----------- |
| Read the key | GET `/api/model-key` | person, browser only | A read |
| Save an own key | PUT `/api/model-key` `{key}` | person, browser only | Checked with OpenRouter first; saving again stores the same key. Refusals: `422 model_key_invalid` (not `sk-or-…`), `422 model_key_rejected` (OpenRouter refused it, or a management key), `502 model_key_unavailable`, `409 model_key_provisioned` |
| Remove an own key | DELETE `/api/model-key` | person, browser only | Removing again changes nothing. `409 model_key_provisioned` for a key Koach provides |

## Endpoints

Add API endpoint documentation here as you build out the service.
