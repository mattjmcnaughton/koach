"""Model keys: the OpenRouter key each User's model calls run on (ADR 0007, T19a).

Each User has at most one live key: their own, pasted in You, or one the
operator provisioned through OpenRouter's management API with a spend limit,
$10 a month unless the operator says otherwise. There is no operator key, so
`resolve_model` refuses a real model for a User without one.

A new User gets a provisioned key when they are created, and so does any
existing User who has never had a key (`provision_account_resources`). A User
who removed their key, or whose key the operator revoked, is not given another
automatically, so a revoke stays in force.

The key is checked with OpenRouter's `GET /key` before it is stored, stored as
Fernet ciphertext under MODEL_KEY_ENCRYPTION_KEY in `model_key_secrets`, apart
from the audited `model_keys` row, decrypted only for a model call, and held as
`SecretStr`. It is never returned, logged, put in an error or written to the
audit log; reads show its last four characters. Only a browser session reaches
the routes that read, set or remove a key, and an OpenRouter call never runs
inside a database transaction.

Operator commands, which run as the User like `koach.seed_user`, are in
`koach.model_keys`.
"""

import re
from decimal import Decimal
from uuid import UUID, uuid4

import structlog
from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr
from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.config import Settings, settings
from koach.errors import NotFoundError
from koach.middleware import request_id
from koach.models.model_keys import ModelKey, ModelKeySecret
from koach.models.users import User
from koach.repositories.base import ConflictError
from koach.services.openrouter import ModelKeyError, OpenRouterKeys, Reset
from koach.services.profile import require_person_in_browser
from koach.services.unit_of_work import Actor, unit_of_work

log = structlog.get_logger(__name__)

# OpenRouter keys are ASCII: anything else could never authenticate, and would
# fail to encode in the Authorization header instead of being refused cleanly.
_KEY = re.compile(r"sk-or-[A-Za-z0-9_-]{14,394}")
# What a provisioned key may spend unless the operator says otherwise (Matt,
# 2026-11-28, as in accanto). OpenRouter takes limits below $1,000,000.
DEFAULT_LIMIT_USD = Decimal("10")
DEFAULT_RESET: Reset = "monthly"
MAX_LIMIT_USD = Decimal("1000000")

Sessions = async_sessionmaker[AsyncSession]


def _actor(user_id: UUID) -> Actor:
    return Actor(
        user_id=user_id, source="person", interface="web", request_id=request_id.get()
    )


def _fernet(config: Settings) -> Fernet:
    key = config.model_key_encryption_key.get_secret_value()
    if not key:
        raise ModelKeyError(
            "model_key_unconfigured",
            "Koach can't store model keys yet. Ask the person who runs it.",
            503,
        )
    return Fernet(key)


def _management(config: Settings) -> str:
    key = config.openrouter_management_key.get_secret_value()
    if not key:
        raise ModelKeyError(
            "management_key_unconfigured",
            "Koach can't manage the keys it provides right now. Ask the person "
            "who runs it.",
            503,
        )
    return key


def _provisioned() -> ModelKeyError:
    return ModelKeyError(
        "model_key_provisioned",
        "Koach provides your key. Ask the person who runs Koach to change it.",
        409,
    )


def _exists() -> ModelKeyError:
    return ModelKeyError("model_key_exists", "That User already has a model key.", 409)


async def _live(session: AsyncSession, user_id: UUID) -> ModelKey | None:
    return await session.scalar(
        select(ModelKey).where(
            ModelKey.user_id == user_id, ModelKey.deleted_at.is_(None)
        )
    )


async def _ever_had_one(session: AsyncSession, user_id: UUID) -> bool:
    return bool(
        await session.scalar(select(exists().where(ModelKey.user_id == user_id)))
    )


async def _lock_user(session: AsyncSession, user_id: UUID) -> None:
    """Serialize one User's key writes, so the later of two wins (3.4)."""
    await session.execute(
        select(User.id).where(User.id == user_id).with_for_update(key_share=True)
    )


async def _remove(session: AsyncSession, row: ModelKey) -> None:
    """Soft-delete a key's row and delete its secret: the key itself is gone."""
    await session.execute(
        delete(ModelKeySecret).where(ModelKeySecret.model_key_id == row.id)
    )
    await session.execute(
        update(ModelKey)
        .where(ModelKey.id == row.id, ModelKey.deleted_at.is_(None))
        .values(deleted_at=func.now())
    )


async def _store(
    session: AsyncSession, row: ModelKey, key: str, fernet: Fernet
) -> None:
    session.add(row)
    await session.flush()
    session.add(
        ModelKeySecret(
            model_key_id=row.id, ciphertext=fernet.encrypt(key.encode()).decode()
        )
    )


# --- the User's own key, from a browser session --------------------------------


async def read(sessions: Sessions, actor: Actor) -> ModelKey | None:
    require_person_in_browser(actor)
    async with sessions() as session:
        return await _live(session, actor.user_id)


async def save_own(
    sessions: Sessions,
    openrouter: OpenRouterKeys,
    actor: Actor,
    key: SecretStr,
    config: Settings = settings,
) -> ModelKey:
    """Check the key with OpenRouter, then store it, replacing an own key.

    A provisioned key stays until the operator revokes it. Saving the same key
    again stores the same key.
    """
    require_person_in_browser(actor)
    user_id = actor.user_id
    secret = key.get_secret_value().strip()
    if not _KEY.fullmatch(secret):
        raise ModelKeyError(
            "model_key_invalid", "Paste an OpenRouter key: it starts with sk-or-.", 422
        )
    fernet = _fernet(config)
    async with sessions() as session:
        row = await _live(session, user_id)
    if row is not None and row.source == "provisioned":
        raise _provisioned()
    await openrouter.check(secret)
    async with unit_of_work(actor, sessions) as session:
        await _lock_user(session, user_id)
        row = await _live(session, user_id)
        if row is not None and row.source == "provisioned":
            raise _provisioned()
        if row is not None:
            await _remove(session, row)
        saved = ModelKey(id=uuid4(), user_id=user_id, source="own", hint=secret[-4:])
        await _store(session, saved, secret, fernet)
    log.info("model_key_saved", source="own")
    return saved


async def remove_own(sessions: Sessions, actor: Actor) -> None:
    """Remove the User's own key; removing it again changes nothing."""
    require_person_in_browser(actor)
    user_id = actor.user_id
    async with unit_of_work(actor, sessions) as session:
        await _lock_user(session, user_id)
        row = await _live(session, user_id)
        if row is not None and row.source == "provisioned":
            raise _provisioned()
        if row is not None:
            await _remove(session, row)
            log.info("model_key_removed", source="own")


async def key_for(
    sessions: Sessions, user_id: UUID, config: Settings = settings
) -> SecretStr | None:
    """The key a User's model calls run on, for `resolve_model(role, key)`."""
    async with sessions() as session:
        found = (
            await session.execute(
                select(ModelKey.source, ModelKeySecret.ciphertext)
                .join(ModelKeySecret, ModelKeySecret.model_key_id == ModelKey.id)
                .where(ModelKey.user_id == user_id, ModelKey.deleted_at.is_(None))
            )
        ).one_or_none()
    if found is None:
        return None
    try:
        return SecretStr(_fernet(config).decrypt(found.ciphertext).decode())
    except InvalidToken:
        fix = (
            "Ask the person who runs Koach to provide it again."
            if found.source == "provisioned"
            else "Paste it again in You."
        )
        raise ModelKeyError(
            "model_key_unreadable", f"Koach can no longer read your key. {fix}", 409
        ) from None


# --- provisioned keys ------------------------------------------------------------


class _TakenError(Exception):
    """The User has, or has had, a key, so none is provisioned."""


async def _provision(
    sessions: Sessions,
    openrouter: OpenRouterKeys,
    config: Settings,
    user_id: UUID,
    limit_usd: Decimal,
    reset: Reset | None,
    *,
    taken,
) -> ModelKey:
    """Create a key in OpenRouter and give it to the User, unless `taken`.

    Raises `_TakenError` when `taken(session, user_id)` holds, before or after
    the key is created. A key created in OpenRouter but not stored, for any
    reason, is deleted there again, since nothing would ever revoke it.
    """
    if not (limit_usd.is_finite() and 0 <= limit_usd < MAX_LIMIT_USD):
        raise ModelKeyError(
            "invalid_limit", "The limit is from $0 to below $1,000,000.", 422
        )
    limit_usd = limit_usd.quantize(Decimal("0.01"))
    management = _management(config)
    fernet = _fernet(config)
    async with sessions() as session:
        if await taken(session, user_id):
            raise _TakenError
    created = await openrouter.create(
        management, f"koach user {user_id}", limit_usd, reset
    )
    try:
        async with unit_of_work(_actor(user_id), sessions) as session:
            await _lock_user(session, user_id)
            if await taken(session, user_id):
                raise _TakenError
            row = ModelKey(
                id=uuid4(),
                user_id=user_id,
                source="provisioned",
                hint=created.key[-4:],
                openrouter_hash=created.hash,
                limit_usd=limit_usd,
                limit_reset=reset,
            )
            await _store(session, row, created.key, fernet)
    except Exception as error:
        try:
            await openrouter.delete(management, created.hash)
        except ModelKeyError:
            # The hash is an identifier, not a secret: the operator deletes it.
            log.error("model_key_orphaned", openrouter_hash=created.hash)
        if isinstance(error, ConflictError):
            raise _TakenError from None
        raise
    log.info("model_key_saved", source="provisioned")
    return row


async def _has_live(session: AsyncSession, user_id: UUID) -> bool:
    return await _live(session, user_id) is not None


async def _default_key_if_never_had_one(
    sessions: Sessions, openrouter: OpenRouterKeys, config: Settings, user_id: UUID
) -> bool:
    """Provision the default key if the User never had one; whether it did."""
    try:
        await _provision(
            sessions,
            openrouter,
            config,
            user_id,
            DEFAULT_LIMIT_USD,
            DEFAULT_RESET,
            taken=_ever_had_one,
        )
    except _TakenError:
        return False
    return True


async def provision_account_resources(
    sessions: Sessions,
    user_id: UUID,
    openrouter: OpenRouterKeys,
    config: Settings = settings,
) -> None:
    """Give a User who has never had a key one with the default limit.

    Runs after each sign-in creates or finds the User, outside any transaction.
    Without the management or encryption key it does nothing. Any failure is
    logged by its type, never raised: the User still signs in, can paste their
    own key, and gets another try at their next sign-in.
    """
    if not (
        config.openrouter_management_key.get_secret_value()
        and config.model_key_encryption_key.get_secret_value()
    ):
        return
    try:
        await _default_key_if_never_had_one(sessions, openrouter, config, user_id)
    except Exception as error:
        # The type only: an exception's message or locals could hold a key.
        reason = (
            error.code if isinstance(error, ModelKeyError) else type(error).__name__
        )
        log.warning("model_key_not_provisioned", reason=reason)


async def _revoke(
    sessions: Sessions, openrouter: OpenRouterKeys, config: Settings, row: ModelKey
) -> None:
    """Delete a provisioned key in OpenRouter, then here.

    A key already gone from OpenRouter counts as deleted, so a revoke that
    failed after OpenRouter deleted it finishes when repeated.
    """
    assert row.openrouter_hash is not None
    await openrouter.delete(_management(config), row.openrouter_hash)
    async with unit_of_work(_actor(row.user_id), sessions) as session:
        await _remove(session, row)
    log.info("model_key_removed", source="provisioned")


async def revoke_provisioned(
    sessions: Sessions,
    user_id: UUID,
    openrouter: OpenRouterKeys | None = None,
    config: Settings = settings,
) -> None:
    """Delete all my data's first step (T10): revoke the User's provisioned key.

    Does nothing for a User with no provisioned key, so it is safe to repeat;
    an own key is the User's, in their own OpenRouter account, and the delete
    removes Koach's copy. Raises when OpenRouter cannot delete it, or when
    OPENROUTER_MANAGEMENT_KEY is unset, so the delete stops instead of leaving
    a key billed to the owner, and the User can try again.
    """
    async with sessions() as session:
        row = await _live(session, user_id)
    if row is not None and row.source == "provisioned":
        await _revoke(sessions, openrouter or OpenRouterKeys(), config, row)


# --- operator commands (koach.model_keys) ------------------------------------------


async def _user_by_email(sessions: Sessions, email: str) -> UUID:
    async with sessions() as session:
        ids = (
            await session.scalars(
                select(User.id).where(func.lower(User.email) == email.strip().lower())
            )
        ).all()
    if len(ids) != 1:
        raise NotFoundError("No single User has that email.")
    return ids[0]


async def provision(
    sessions: Sessions,
    openrouter: OpenRouterKeys,
    email: str,
    limit_usd: Decimal = DEFAULT_LIMIT_USD,
    reset: Reset | None = DEFAULT_RESET,
    config: Settings = settings,
) -> tuple[UUID, ModelKey]:
    """Provision a key for the User with this email; refused if they have one."""
    user_id = await _user_by_email(sessions, email)
    try:
        row = await _provision(
            sessions, openrouter, config, user_id, limit_usd, reset, taken=_has_live
        )
    except _TakenError:
        raise _exists() from None
    return user_id, row


async def provision_missing(
    sessions: Sessions, openrouter: OpenRouterKeys, config: Settings = settings
) -> list[UUID]:
    """Give the default key to every allowlisted User who never had one."""
    _management(config)
    async with sessions() as session:
        users = (
            await session.execute(
                select(User.id, User.email)
                .where(~exists().where(ModelKey.user_id == User.id))
                .order_by(User.created_at)
            )
        ).all()
    allowed = config.allowed_emails()
    return [
        user.id
        for user in users
        if user.email.lower() in allowed
        and await _default_key_if_never_had_one(sessions, openrouter, config, user.id)
    ]


async def revoke(
    sessions: Sessions,
    openrouter: OpenRouterKeys,
    email: str,
    config: Settings = settings,
) -> UUID:
    """Revoke the provisioned key of the User with this email.

    They then have no key until they paste their own, or the operator
    provisions another: sign-in does not replace a revoked key.
    """
    user_id = await _user_by_email(sessions, email)
    async with sessions() as session:
        row = await _live(session, user_id)
    if row is None or row.source != "provisioned":
        raise ModelKeyError(
            "model_key_not_provisioned", "That User has no provisioned key.", 404
        )
    await _revoke(sessions, openrouter, config, row)
    return user_id
