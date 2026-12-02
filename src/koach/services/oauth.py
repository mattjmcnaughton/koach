"""Koach as the OAuth authorization server for its MCP server (R3 TDD 5, ADR 0011).

Follows aleph's `services/oauth.py`, changed where Koach differs (TDD 5.9):

- **Requests.** `GET /oauth/authorize` stores a checked request in
  `oauth_requests` as `pending` for 10 minutes, bound to the browser by the
  `koach_oauth` cookie, whose SHA-256 is the request's `binding_digest`. Koach's
  Sign-ins are server-side rows, so the request waits in a table rather than in
  a signed session as aleph's does.
- **Consent.** The person answers once, through `PERSON_ONLY` routes: the first
  answer wins with a conditional `pending → approved` or `pending → denied`
  update. Approving stores a one-time code's digest, good for 60 seconds. At
  most 10 approvals per User per hour.
- **Codes.** Redeeming is one conditional update on `code_used_at IS NULL`, so
  two machines cannot both redeem a code (constitution 3.4). The code is spent
  from then on, whatever the checks find. When they pass, the same transaction
  creates the connection: a row in `api_keys` with the client's ID and host,
  whose `key_hash` is the access token's SHA-256. A code presented again
  revokes the connection it created, since a replayed code means it leaked;
  within `RACE_WINDOW` of its redemption it is refused without revoking, so
  two redemptions at once leave one working connection.
- **Limits.** At most `REQUESTS_PER_HOUR` authorize requests an hour from
  everyone, checked before the client's document is fetched, since authorize
  needs no sign-in; approvals are serialized per User, so the 10 an hour hold
  under concurrent answers.
- **Refresh.** Rotates both tokens on the same row, so You keeps one entry per
  connection. Access tokens last an hour; refresh tokens 90 days from their
  last use (Q6 default, awaiting Matt). The replaced refresh token's digest
  moves to `previous_refresh_digest`, and presenting it revokes the
  connection. Within `RACE_WINDOW` of the rotation it is refused without
  revoking: that is the client's own second refresh running at once, and
  revoking would end the pair the first one just received. A thief replaying
  that soon gets nothing either.

A connection then acts exactly as a key does (`services.api_keys`): the same
actor, the audit log, the agent mode, Read only's refusals, and revoking.
Tokens and codes are `secrets.token_urlsafe(32)`, stored only as SHA-256
digests, and never logged; errors carry fixed descriptions that never quote
what was sent.
"""

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode, urlsplit
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.config import Settings, settings
from koach.errors import AppError, NotFoundError
from koach.middleware import request_id
from koach.models.api_keys import ApiKey
from koach.models.oauth_requests import OAuthRequest, RequestStatus
from koach.models.profiles import AgentMode, Profile
from koach.models.users import User
from koach.services.api_keys import close_for_agent, digest, key_actor
from koach.services.oauth_metadata import ClientMetadata
from koach.services.profile import require_person_in_browser
from koach.services.unit_of_work import Actor, set_actor

Sessions = async_sessionmaker[AsyncSession]

SCOPE = "mcp"
REQUEST_LIFETIME = timedelta(minutes=10)
CODE_LIFETIME = timedelta(seconds=60)
ACCESS_TOKEN_LIFETIME = timedelta(hours=1)
# From the refresh token's last use, matching how long a browser stays signed
# in (ACC-2; Q6 default, awaiting Matt).
REFRESH_TOKEN_LIFETIME = timedelta(days=90)
APPROVALS_PER_HOUR = 10
# Authorize needs no sign-in and makes an outbound fetch, so it is capped for
# everyone, as Request access is.
REQUESTS_PER_HOUR = 300
# A code or replaced refresh token presented this soon after it was used is a
# redemption or refresh that ran at once with the first, not a replay: it is
# refused without revoking, so the first one's tokens keep working.
RACE_WINDOW = timedelta(seconds=10)
# Each new request deletes requests this long past their expiry, so no job.
PRUNE_AFTER = timedelta(days=1)


def issuer(config: Settings = settings) -> str:
    """Koach's configured origin, never the request's `Host`."""
    return config.public_origin.rstrip("/")


def resource(config: Settings = settings) -> str:
    """The protected resource: the MCP server (RFC 8707)."""
    return issuer(config) + "/mcp"


def is_our_resource(value: str | None, config: Settings = settings) -> bool:
    return value is None or value.rstrip("/") == resource(config)


def _now() -> datetime:
    return datetime.now(UTC)


class WrongBrowserError(AppError):
    """The request was started in another browser, or answered by another User."""

    status_code = 403
    code = "oauth_wrong_browser"

    def __init__(self) -> None:
        super().__init__("Open this link in the browser that started it.")


class RequestExpiredError(AppError):
    status_code = 410
    code = "oauth_expired"

    def __init__(self) -> None:
        super().__init__("This request has expired. Start again in the app.")


class AlreadyAnsweredError(AppError):
    status_code = 409
    code = "oauth_answered"

    def __init__(self) -> None:
        super().__init__("This request was already answered.")


class TooManyApprovalsError(AppError):
    status_code = 429
    code = "too_many_approvals"

    def __init__(self) -> None:
        super().__init__(
            "You've connected 10 apps in the last hour. Try again in an hour."
        )


class TooManyRequestsError(Exception):
    """More authorize requests this hour than Koach takes from everyone."""


class OAuthError(Exception):
    """An RFC 6749 token error: `error` is the code, with a fixed description."""

    def __init__(self, error: str, description: str) -> None:
        super().__init__(description)
        self.error = error
        self.description = description


def _invalid_grant() -> OAuthError:
    return OAuthError("invalid_grant", "The grant is invalid, expired or used.")


@dataclass(frozen=True)
class RequestView:
    """What the consent page shows: untrusted client text, shown as plain text."""

    id: UUID
    client_name: str
    client_host: str
    redirect_host: str
    loopback: bool
    agent_mode: AgentMode
    status: RequestStatus


@dataclass(frozen=True)
class TokenSet:
    access_token: str
    refresh_token: str
    expires_in: int


def pkce_matches(verifier: str, challenge: str) -> bool:
    """RFC 7636 S256: `BASE64URL(SHA256(verifier)) == challenge`."""
    if not 43 <= len(verifier) <= 128:
        return False
    hashed = hashlib.sha256(verifier.encode("ascii", "replace")).digest()
    expected = base64.urlsafe_b64encode(hashed).rstrip(b"=").decode()
    return hmac.compare_digest(expected, challenge)


def is_our_scope(value: str | None) -> bool:
    return value is None or not set(value.split()) - {SCOPE}


async def check_request_rate(sessions: Sessions) -> None:
    """Refuse an authorize request past the hourly cap, before any fetch."""
    async with sessions() as session:
        recent = await session.scalar(
            select(func.count()).where(
                OAuthRequest.created_at > func.now() - timedelta(hours=1)
            )
        )
    if (recent or 0) >= REQUESTS_PER_HOUR:
        raise TooManyRequestsError()


async def begin_request(
    sessions: Sessions,
    client: ClientMetadata,
    *,
    redirect_uri: str,
    code_challenge: str,
    state: str | None,
) -> tuple[UUID, str]:
    """Store a checked request; returns its ID and the browser's binding."""
    binding = secrets.token_urlsafe(32)
    new_id = uuid4()
    async with sessions.begin() as session:
        await session.execute(
            delete(OAuthRequest).where(
                OAuthRequest.expires_at < func.now() - PRUNE_AFTER
            )
        )
        session.add(
            OAuthRequest(
                id=new_id,
                client_id=client.client_id,
                client_name=client.client_name,
                client_host=client.host,
                redirect_uri=redirect_uri,
                loopback=client.loopback,
                code_challenge=code_challenge,
                state=state,
                binding_digest=digest(binding),
                status="pending",
                expires_at=func.now() + REQUEST_LIFETIME,
            )
        )
    return new_id, binding


async def _bound(
    session: AsyncSession, actor: Actor, request_id_: UUID, binding: str | None
) -> OAuthRequest:
    """The request, if this browser started it and no other User answered it."""
    row = await session.scalar(
        select(OAuthRequest)
        .where(OAuthRequest.id == request_id_)
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise NotFoundError()
    if not binding or not hmac.compare_digest(digest(binding), row.binding_digest):
        raise WrongBrowserError()
    if row.user_id is not None and row.user_id != actor.user_id:
        raise WrongBrowserError()
    return row


async def read_request(
    sessions: Sessions, actor: Actor, request_id_: UUID, binding: str | None
) -> RequestView:
    """The request for the consent page (`PERSON_ONLY`)."""
    require_person_in_browser(actor)
    async with sessions() as session:
        row = await _bound(session, actor, request_id_, binding)
        mode = await session.scalar(
            # The mode this connection will write under: outside agents' (T80).
            select(Profile.external_agent_mode).where(
                Profile.user_id == actor.user_id, Profile.deleted_at.is_(None)
            )
        )
    if mode is None:
        raise NotFoundError("This account has no profile yet. Sign in again.")
    if row.status == "pending" and row.expires_at <= _now():
        raise RequestExpiredError()
    return RequestView(
        id=row.id,
        client_name=row.client_name,
        client_host=row.client_host,
        redirect_host=urlsplit(row.redirect_uri).netloc,
        loopback=row.loopback,
        agent_mode=mode,
        status=row.status,
    )


def _back(row: OAuthRequest, params: dict[str, str]) -> str:
    """The client's redirect URI with `params`, `state` as it came, and `iss`."""
    state = {"state": row.state} if row.state is not None else {}
    query = urlencode({**params, **state, "iss": issuer()})
    separator = "&" if "?" in row.redirect_uri else "?"
    return f"{row.redirect_uri}{separator}{query}"


async def _answer(
    sessions: Sessions,
    actor: Actor,
    request_id_: UUID,
    binding: str | None,
    approving: bool,
    **values,
) -> OAuthRequest:
    """Answer a pending request once: the first answer wins."""
    require_person_in_browser(actor)
    async with sessions.begin() as session:
        await _bound(session, actor, request_id_, binding)
        if approving:
            # One approval at a time per User, so the count below holds.
            await session.execute(
                select(func.pg_advisory_xact_lock(func.hashtext(str(actor.user_id))))
            )
            approvals = await session.scalar(
                select(func.count()).where(
                    OAuthRequest.user_id == actor.user_id,
                    OAuthRequest.status == "approved",
                    OAuthRequest.answered_at > func.now() - timedelta(hours=1),
                )
            )
            if (approvals or 0) >= APPROVALS_PER_HOUR:
                raise TooManyApprovalsError()
        answered = await session.scalar(
            update(OAuthRequest)
            .where(
                OAuthRequest.id == request_id_,
                OAuthRequest.status == "pending",
                OAuthRequest.expires_at > func.now(),
            )
            .values(user_id=actor.user_id, answered_at=func.now(), **values)
            .returning(OAuthRequest)
        )
        if answered is None:
            row = await _bound(session, actor, request_id_, binding)
            if row.status != "pending":
                raise AlreadyAnsweredError()
            raise RequestExpiredError()
        return answered


async def approve(
    sessions: Sessions,
    actor: Actor,
    request_id_: UUID,
    binding: str | None,
    name: str,
) -> str:
    """Approve as the connection named `name`; returns where the browser goes."""
    code = secrets.token_urlsafe(32)
    row = await _answer(
        sessions,
        actor,
        request_id_,
        binding,
        True,
        status="approved",
        name=name,
        code_digest=digest(code),
        code_expires_at=func.now() + CODE_LIFETIME,
    )
    return _back(row, {"code": code})


async def deny(
    sessions: Sessions, actor: Actor, request_id_: UUID, binding: str | None
) -> str:
    """Deny; returns the client's redirect with `error=access_denied`."""
    row = await _answer(sessions, actor, request_id_, binding, False, status="denied")
    return _back(row, {"error": "access_denied"})


async def _revoke(session: AsyncSession, user_id: UUID, key_id: UUID) -> None:
    """Revoke a connection whose code or refresh token was replayed."""
    await set_actor(session, key_actor(user_id, key_id, request_id.get()))
    await session.execute(
        update(ApiKey)
        .where(ApiKey.id == key_id, ApiKey.revoked_at.is_(None))
        .values(revoked_at=func.now())
    )
    await close_for_agent(session, user_id, str(key_id))


async def redeem_code(
    sessions: Sessions,
    *,
    code: str,
    client_id: str,
    redirect_uri: str,
    code_verifier: str,
) -> TokenSet:
    """Redeem a code once for a new connection's tokens."""
    if not code:
        raise OAuthError("invalid_request", "A code is required.")
    code_digest = digest(code)
    access, refresh_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    failure: OAuthError | None = None
    async with sessions.begin() as session:
        grant = await session.scalar(
            update(OAuthRequest)
            .where(
                OAuthRequest.code_digest == code_digest,
                OAuthRequest.code_used_at.is_(None),
                OAuthRequest.code_expires_at > func.now(),
            )
            .values(code_used_at=func.now())
            .returning(OAuthRequest)
        )
        if grant is None:
            spent = (
                await session.execute(
                    select(OAuthRequest.user_id, OAuthRequest.api_key_id).where(
                        OAuthRequest.code_digest == code_digest,
                        # Redeemed longer ago than a redemption running at once.
                        OAuthRequest.code_used_at < func.now() - RACE_WINDOW,
                    )
                )
            ).one_or_none()
            if spent is not None and spent.user_id and spent.api_key_id:
                await _revoke(session, spent.user_id, spent.api_key_id)
            failure = _invalid_grant()
        elif (
            grant.client_id != client_id
            or grant.redirect_uri != redirect_uri
            or not pkce_matches(code_verifier, grant.code_challenge)
        ):
            # The code stays spent: it is never worth a second try.
            failure = _invalid_grant()
        else:
            assert grant.user_id is not None and grant.name is not None
            key_id = uuid4()
            await set_actor(session, key_actor(grant.user_id, key_id, request_id.get()))
            session.add(
                ApiKey(
                    id=key_id,
                    user_id=grant.user_id,
                    name=grant.name,
                    key_hash=digest(access),
                    client_id=grant.client_id,
                    client_host=grant.client_host,
                    expires_at=func.now() + ACCESS_TOKEN_LIFETIME,
                    refresh_digest=digest(refresh_token),
                    refresh_expires_at=func.now() + REFRESH_TOKEN_LIFETIME,
                )
            )
            await session.flush()
            await session.execute(
                update(OAuthRequest)
                .where(OAuthRequest.id == grant.id)
                .values(api_key_id=key_id)
            )
    if failure is not None:
        raise failure
    return TokenSet(access, refresh_token, int(ACCESS_TOKEN_LIFETIME.total_seconds()))


async def refresh(
    sessions: Sessions,
    *,
    refresh_token: str,
    client_id: str,
    config: Settings = settings,
) -> TokenSet:
    """Rotate a connection's tokens; a replaced refresh token revokes it."""
    if not refresh_token:
        raise OAuthError("invalid_request", "A refresh token is required.")
    presented = digest(refresh_token)
    access, new_refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    rotated = None
    async with sessions.begin() as session:
        current = (
            await session.execute(
                select(ApiKey.id, ApiKey.user_id, User.email)
                .join(User, User.id == ApiKey.user_id)
                .where(ApiKey.refresh_digest == presented)
            )
        ).one_or_none()
        if current is None:
            replaced = (
                await session.execute(
                    select(ApiKey.id, ApiKey.user_id).where(
                        ApiKey.previous_refresh_digest == presented,
                        # Rotated more than RACE_WINDOW ago: the access token
                        # it issued then lasts ACCESS_TOKEN_LIFETIME.
                        ApiKey.expires_at
                        < func.now() + ACCESS_TOKEN_LIFETIME - RACE_WINDOW,
                    )
                )
            ).one_or_none()
            if replaced is not None:
                await _revoke(session, replaced.user_id, replaced.id)
        elif current.email.lower() in config.allowed_emails():
            await set_actor(
                session, key_actor(current.user_id, current.id, request_id.get())
            )
            # Conditional on the current digest: of two refreshes at once, one
            # rotates and the other finds nothing.
            rotated = await session.scalar(
                update(ApiKey)
                .where(
                    ApiKey.id == current.id,
                    ApiKey.refresh_digest == presented,
                    ApiKey.client_id == client_id,
                    ApiKey.revoked_at.is_(None),
                    ApiKey.deleted_at.is_(None),
                    ApiKey.refresh_expires_at > func.now(),
                )
                .values(
                    key_hash=digest(access),
                    expires_at=func.now() + ACCESS_TOKEN_LIFETIME,
                    refresh_digest=digest(new_refresh),
                    previous_refresh_digest=presented,
                    refresh_expires_at=func.now() + REFRESH_TOKEN_LIFETIME,
                )
                .returning(ApiKey.id)
            )
    if rotated is None:
        raise _invalid_grant()
    return TokenSet(access, new_refresh, int(ACCESS_TOKEN_LIFETIME.total_seconds()))
