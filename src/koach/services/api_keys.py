"""API keys: how an external agent reaches Koach (D15, ACC-2, PLAT-6, TDD 8a).

As in accanto: a key is `secrets.token_urlsafe(32)`, shown once when it is
created, stored only as its SHA-256 digest, with no expiry. Revoking stamps
`revoked_at`, and a revoked key is refused on its next call.

- **Browser only.** Creating, listing and revoking a key needs the person on
  the web (`require_person_in_browser`), and the routes refuse any
  `Authorization` header, so no key, MCP client or agent manages keys, its own
  included. No catalog tool reaches them.
- **Only at `/mcp`.** `authenticate_agent` is called only by the MCP server;
  every `/api` route refuses an `Authorization` header, so a key or access
  token sent there is refused.
- **Connections** (R3, ADR 0011) are rows here too, created by OAuth
  (`services.oauth`): an access token is accepted while its `expires_at` is
  ahead, and otherwise a connection is a key in every way, its name, actor,
  audit, listing and revoking included. Revoking stamps `revoked_at`, which
  ends its access and refresh tokens at once.
- **Identity.** A key's name is its external agent's name. Its actor is source
  `agent`, `agent_id` the key's ID, interface `mcp`, so the audit log records
  the key and entries show its name (LOG-2). Every call re-checks the key, its
  User and the sign-up allowlist (ADR 0001).
- **Repeat-safe.** A create takes a client-chosen ID: repeating it returns the
  key's row without the key, which was shown once; the same ID with another
  name is a conflict. Revoking again changes nothing.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.config import Settings, settings
from koach.errors import AppError, NotFoundError
from koach.models.api_keys import ApiKey
from koach.models.offers import Offer
from koach.models.users import User
from koach.repositories.api_keys import ApiKeyRepository
from koach.repositories.base import ConflictError
from koach.services.profile import require_person_in_browser
from koach.services.unit_of_work import Actor, unit_of_work

Sessions = async_sessionmaker[AsyncSession]

# `last_used_at` is written at most this often, so each call does not add an
# audit row; the list shows when a key was last used to the hour.
LAST_USED_EVERY = timedelta(hours=1)


def digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


@dataclass(frozen=True)
class CreatedKey:
    """A key's row, and the key itself the one time it is created."""

    row: ApiKey
    key: str | None


@dataclass(frozen=True)
class KeyActor:
    """Who an API key acts as: its User, and the key as the external agent."""

    user_id: UUID
    key_id: UUID


async def create_key(
    sessions: Sessions, actor: Actor, key_id: UUID, name: str
) -> CreatedKey:
    """Create a key named `name`; the key is in the result only this once."""
    require_person_in_browser(actor)
    key = secrets.token_urlsafe(32)
    async with unit_of_work(actor, sessions) as session:
        keys = ApiKeyRepository(session, actor.user_id)
        existing = await keys.get(key_id)
        if existing is not None and existing.name == name:
            # A repeat: the key was shown once, and only its digest is kept.
            return CreatedKey(existing, None)
        # Another name for the same ID is a conflict, raised by `create`.
        try:
            row = await keys.create(
                key_id,
                name=name,
                key_hash=digest(key),
                last_used_at=None,
                revoked_at=None,
            )
        except ConflictError:
            row = None
    if row is None:
        # The same create, running at once: answer as a repeat, if it is one.
        return await _repeat(sessions, actor.user_id, key_id, name)
    return CreatedKey(row, key)


async def _repeat(sessions: Sessions, user_id: UUID, key_id: UUID, name: str):
    async with sessions() as session:
        existing = await ApiKeyRepository(session, user_id).get(key_id)
    if existing is None or existing.name != name:
        raise ConflictError(f"{key_id} already exists with different input")
    return CreatedKey(existing, None)


@dataclass(frozen=True)
class AgentCredentials:
    """The User's keys and their OAuth connections, each newest first."""

    keys: list[ApiKey]
    connections: list[ApiKey]


async def list_keys(sessions: Sessions, actor: Actor) -> AgentCredentials:
    """The User's keys and connections, revoked ones too, newest first."""
    require_person_in_browser(actor)
    async with sessions() as session:
        rows = await session.scalars(
            ApiKeyRepository(session, actor.user_id)
            .select()
            .order_by(ApiKey.created_at.desc(), ApiKey.id)
        )
        everything = list(rows.all())
    return AgentCredentials(
        keys=[r for r in everything if r.client_id is None],
        connections=[r for r in everything if r.client_id is not None],
    )


async def revoke_key(sessions: Sessions, actor: Actor, key_id: UUID) -> ApiKey:
    """Revoke a key, or disconnect a connection, at once; again changes nothing."""
    require_person_in_browser(actor)
    async with unit_of_work(actor, sessions) as session:
        keys = ApiKeyRepository(session, actor.user_id)
        if await keys.get(key_id) is None:
            raise NotFoundError()
        await session.execute(
            update(ApiKey)
            .where(
                ApiKey.id == key_id,
                ApiKey.user_id == actor.user_id,
                ApiKey.revoked_at.is_(None),
            )
            .values(revoked_at=func.now())
        )
        # Its open offers close with it, so none is applied by mistake (Q10).
        await close_for_agent(session, actor.user_id, str(key_id))
        row = await keys.get(key_id)
        assert row is not None
        await session.refresh(row)
        return row


class AgentDisconnectedError(AppError):
    """The key or connection was revoked after this call was authenticated."""

    status_code = 401
    code = "invalid_key"

    def __init__(self) -> None:
        super().__init__("This key or connection was revoked.")


async def hold_agent(session: AsyncSession, actor: Actor) -> None:
    """Lock an external agent's key or connection row until the transaction ends.

    The catalog's wrapper takes it for every MCP write, before the mode's
    `FOR SHARE`, so one agent's writes take turns: its offers count and find
    each other in order, and a revoke waits for a write in flight. Two
    different agents can still both edit the profile at once, as before.
    """
    assert actor.agent_id is not None
    row = (
        await session.execute(
            select(ApiKey.revoked_at)
            .where(
                ApiKey.id == UUID(actor.agent_id),
                ApiKey.user_id == actor.user_id,
                ApiKey.deleted_at.is_(None),
            )
            .with_for_update()
        )
    ).one_or_none()
    if row is None or row.revoked_at is not None:
        raise AgentDisconnectedError()


async def close_for_agent(session: AsyncSession, user_id: UUID, agent_id: str) -> None:
    """Revoking an agent closes its open offers as declined, in the revoking
    transaction, so nothing it left can be applied by mistake (R3 Q10 default).

    Here rather than in `services.offers`, which imports the tool catalog, whose
    tools import this module.
    """
    await session.execute(
        update(Offer)
        .where(
            Offer.user_id == user_id,
            Offer.agent_id == agent_id,
            Offer.status == "open",
            Offer.deleted_at.is_(None),
        )
        .values(status="declined", decided_at=func.now(), disconnected=True)
    )


def key_actor(user_id: UUID, key_id: UUID, request_id: str | None = None) -> Actor:
    return Actor(
        user_id=user_id,
        source="agent",
        interface="mcp",
        agent_id=str(key_id),
        request_id=request_id,
    )


async def authenticate_agent(
    sessions: Sessions,
    key: str,
    request_id: str | None = None,
    config: Settings = settings,
) -> KeyActor | None:
    """The external agent a key or access token belongs to, or None: unknown,
    revoked, an expired access token, or its User deleted or off the sign-up
    allowlist. Checked on every call."""
    async with sessions() as session:
        row = (
            await session.execute(
                select(ApiKey.id, ApiKey.last_used_at, User.id, User.email)
                .join(User, User.id == ApiKey.user_id)
                .where(
                    ApiKey.key_hash == digest(key),
                    ApiKey.revoked_at.is_(None),
                    ApiKey.deleted_at.is_(None),
                    # A key never expires; a connection's access token does.
                    or_(ApiKey.client_id.is_(None), ApiKey.expires_at > func.now()),
                )
            )
        ).one_or_none()
    if row is None:
        return None
    key_id, last_used_at, user_id, email = row
    if email.lower() not in config.allowed_emails():
        return None
    now = datetime.now(UTC)
    if last_used_at is None or last_used_at < now - LAST_USED_EVERY:
        actor = key_actor(user_id, key_id, request_id)
        async with unit_of_work(actor, sessions) as session:
            await session.execute(
                update(ApiKey)
                .where(ApiKey.id == key_id, ApiKey.revoked_at.is_(None))
                .values(last_used_at=func.now())
            )
    return KeyActor(user_id, key_id)


# The built-in agent's name where the person reads it (LOG-2).
BUILT_IN_AGENT_NAMES = {"koach": "Koach"}


async def agent_names(
    session: AsyncSession, user_id: UUID, agent_ids: set[str]
) -> dict[str, str]:
    """The names of the agents among `agent_ids`, by agent ID: the built-in
    agent's, and each external agent's key or connection name, revoked or not."""
    names = {a: BUILT_IN_AGENT_NAMES[a] for a in agent_ids if a in BUILT_IN_AGENT_NAMES}
    ids = []
    for agent_id in agent_ids:
        try:
            ids.append(UUID(agent_id))
        except ValueError:
            continue
    if not ids:
        return names
    rows = await session.execute(
        select(ApiKey.id, ApiKey.name).where(
            ApiKey.user_id == user_id, ApiKey.id.in_(ids)
        )
    )
    return names | {str(key_id): name for key_id, name in rows.all()}
