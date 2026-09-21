# API Reference

## Health

| Method | Path | Description |
| ------ | ---- | ----------- |
| GET | `/healthz` | Liveness probe — returns 200 if the process is alive |
| GET | `/readyz` | Readiness probe — returns 200 if the service is ready to accept traffic |

## Endpoints

| Method | Path | Authentication | Description |
| ------ | ---- | -------------- | ----------- |
| GET | `/auth/login` | Public | Begin the configured OIDC authorization-code flow |
| GET | `/auth/callback` | Provider callback | Verify the code and establish an owner session |
| POST | `/auth/logout` | Optional | Clear the local Koach session; returns 204 |
| GET | `/api/v1/auth/session` | Optional | Return `{authenticated: false, account: null}` or the current owner account; always returns 200 |
| GET | `/api/v1/account` | Owner | Read the owner account and IANA time zone |
| PATCH | `/api/v1/account` | Owner | Validate and save `{ "time_zone": "America/New_York" }` |

Protected endpoints return 401 without a valid owner session. Account ownership
always comes from the signed session's local Account UUID; request headers, query
parameters, and submitted account IDs do not select an account. Missing resources
inside later owner-scoped collections return 404 rather than exposing other owners.
