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

## Endpoints

Add API endpoint documentation here as you build out the service.
