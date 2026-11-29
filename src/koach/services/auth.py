"""Sign-in with OIDC, Sign-ins and the R0 profile (ADR 0001, D8, TDD 4.1 and 5.1).

The flow follows accanto's: the sign-in start stores a hashed `state` and a
hashed browser binding, the nonce and the PKCE verifier for 10 minutes; the
callback consumes them once, exchanges the code, verifies the ID token, admits
an allowlisted and verified address, and issues a Sign-in. A User is identified
by issuer and subject, never by email.

Signing out also ends the provider's session: the browser is sent to the
provider's `end_session_endpoint` with the Sign-in's ID token as
`id_token_hint`, so the provider signs out without asking and returns to the
sign-in page (RP-initiated logout).
"""

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4
from zoneinfo import available_timezones

import httpx
from authlib.common.urls import add_params_to_uri
from authlib.integrations.httpx_client import AsyncOAuth2Client
from authlib.oidc.core import CodeIDToken
from joserfc import jwt
from joserfc.jwk import KeySet
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.config import Settings
from koach.domain.units import Units
from koach.errors import AppError
from koach.middleware import request_id
from koach.models.profiles import Profile
from koach.models.sign_ins import SignIn, SignInStart
from koach.models.users import User
from koach.repositories.training import ExerciseRepository
from koach.seeds.exercises import seed_unit
from koach.services import model_keys
from koach.services.openrouter import OpenRouterKeys
from koach.services.profile import require_person_in_browser
from koach.services.unit_of_work import Actor, unit_of_work

SIGN_IN_LIFETIME = timedelta(days=90)
# A Sign-in's last use is written at most once a day, so reads stay reads:
# no row lock and no audit row per request (accanto took 2.5 s per request on
# Neon while it locked session rows). Its 90 days run from within a day of the
# last visit; the cookie itself is renewed on every response.
RENEW_AFTER = timedelta(days=1)
START_LIFETIME = timedelta(minutes=10)
# Where a sign-in may land instead of Today: only an OAuth consent page, so
# `return_to` cannot send the browser off Koach (R3 TDD 5.4).
RETURN_TO = re.compile(r"/connect/[0-9a-f-]{36}")


@cache
def time_zones() -> frozenset[str]:
    return frozenset(available_timezones())


# The app refuses to start without time zone data: a wrong zone misdates every
# entry, so there is no fallback (TDD 5.1).
if not time_zones():
    raise RuntimeError("zoneinfo has no time zone data; install tzdata")


class SignInRefusedError(AppError):
    """A sign-in that cannot go on; `code` names the message the page shows."""

    status_code = 400

    def __init__(self, code: str) -> None:
        super().__init__(f"Sign-in was refused: {code}.")
        self.code = code


@dataclass(frozen=True)
class CurrentUser:
    """The User a request is signed in as, through which Sign-in."""

    user_id: UUID
    email: str
    sign_in_id: UUID


def units_for(language: str) -> Units:
    """`us` for a language tag whose region is US, such as en-US; else metric."""
    # BCP 47 subtags are case-insensitive; the region is the first two-letter one.
    regions = [p.upper() for p in re.split(r"[-_]", language)[1:] if len(p) == 2]
    return "us" if regions[:1] == ["US"] else "metric"


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _actor(user_id: UUID) -> Actor:
    return Actor(
        user_id=user_id, source="person", interface="web", request_id=request_id.get()
    )


def _now() -> datetime:
    return datetime.now(UTC)


class OIDCProvider:
    """The provider's endpoints, read from its discovery document each time."""

    def __init__(
        self, config: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.config = config
        self.transport = transport

    @property
    def redirect_base(self) -> str:
        return self.config.public_origin.rstrip("/")

    @property
    def redirect_uri(self) -> str:
        return self.redirect_base + "/api/auth/callback"

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=self.transport, timeout=10, follow_redirects=False
        )

    async def metadata(self) -> dict[str, Any]:
        issuer = self.config.oidc_issuer
        async with self._http() as client:
            response = await client.get(
                issuer.rstrip("/") + "/.well-known/openid-configuration"
            )
            response.raise_for_status()
            data = response.json()
        if data.get("issuer") != issuer:
            raise ValueError("the provider reports another issuer")
        scheme = urlsplit(issuer).scheme
        for field in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
            if urlsplit(data.get(field, "")).scheme != scheme:
                raise ValueError(f"the provider's {field} is not on {scheme}")
        return data

    def _client(self) -> AsyncOAuth2Client:
        return AsyncOAuth2Client(
            client_id=self.config.oidc_client_id,
            client_secret=self.config.oidc_client_secret.get_secret_value(),
            token_endpoint_auth_method="client_secret_post",
            redirect_uri=self.redirect_uri,
            scope="openid email",
            code_challenge_method="S256",
            transport=self.transport,
            timeout=10,
            follow_redirects=False,
        )

    async def authorization_url(
        self, state: str, nonce: str, verifier: str, *, prompt_login: bool
    ) -> str:
        metadata = await self.metadata()
        extra = {"prompt": "login"} if prompt_login else {}
        async with self._client() as client:
            url, _ = client.create_authorization_url(
                metadata["authorization_endpoint"],
                state=state,
                nonce=nonce,
                code_verifier=verifier,
                **extra,
            )
        return url

    async def identity(
        self, code: str, nonce: str, verifier: str
    ) -> tuple[dict[str, Any], str]:
        """The verified ID token's claims, and the token itself."""
        metadata = await self.metadata()
        async with self._client() as client:
            token = await client.fetch_token(
                metadata["token_endpoint"], code=code, code_verifier=verifier
            )
        async with self._http() as client:
            response = await client.get(metadata["jwks_uri"])
            response.raise_for_status()
            keys = KeySet.import_key_set(response.json())
        id_token = token["id_token"]
        decoded = jwt.decode(id_token, keys, algorithms=["RS256", "ES256"])
        claims = CodeIDToken(
            decoded.claims,
            decoded.header,
            {
                "iss": {"essential": True, "value": self.config.oidc_issuer},
                "aud": {"essential": True, "value": self.config.oidc_client_id},
            },
            {"nonce": nonce, "client_id": self.config.oidc_client_id},
        )
        claims.validate(leeway=60)
        # Required even from a provider that says it does not support nonces.
        if not isinstance(claims.get("nonce"), str) or not hmac.compare_digest(
            claims["nonce"], nonce
        ):
            raise ValueError("the ID token's nonce does not match")
        if not isinstance(claims.get("sub"), str) or not claims["sub"]:
            raise ValueError("the ID token has no subject")
        return dict(claims), id_token

    async def end_session_url(self, id_token: str | None) -> str | None:
        """Where to send the browser to end the provider's session, if anywhere."""
        endpoint = (await self.metadata()).get("end_session_endpoint")
        if not endpoint:
            return None
        params = [
            ("client_id", self.config.oidc_client_id),
            ("post_logout_redirect_uri", self.redirect_base + "/sign-in"),
        ]
        if id_token:
            params.append(("id_token_hint", id_token))
        return add_params_to_uri(endpoint, params)


async def begin_sign_in(
    sessions: async_sessionmaker[AsyncSession],
    provider: OIDCProvider,
    *,
    time_zone: str,
    language: str,
    prompt_login: bool = False,
    return_to: str | None = None,
) -> tuple[str, str]:
    """Start a sign-in; returns the browser binding and the provider's URL.

    An unknown time zone is refused: the profile it would seed would misdate
    every entry (D8). A `return_to` other than a consent page is dropped, so
    the sign-in lands on Today.
    """
    if time_zone not in time_zones():
        raise SignInRefusedError("time_zone")
    state, binding, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(4))
    try:
        url = await provider.authorization_url(
            state, nonce, verifier, prompt_login=prompt_login
        )
    except (httpx.HTTPError, ValueError):
        raise SignInRefusedError("unavailable") from None
    async with sessions.begin() as session:
        await session.execute(
            delete(SignInStart).where(SignInStart.expires_at <= func.now())
        )
        session.add(
            SignInStart(
                id=uuid4(),
                state_hash=_digest(state),
                binding_hash=_digest(binding),
                nonce=nonce,
                code_verifier=verifier,
                time_zone=time_zone,
                units=units_for(language),
                expires_at=_now() + START_LIFETIME,
                return_to=(
                    return_to if return_to and RETURN_TO.fullmatch(return_to) else None
                ),
            )
        )
    return binding, url


async def finish_sign_in(
    sessions: async_sessionmaker[AsyncSession],
    provider: OIDCProvider,
    openrouter: OpenRouterKeys,
    *,
    state: str | None,
    binding: str | None,
    code: str | None,
) -> tuple[str, str | None]:
    """Finish a sign-in from the provider's callback; returns the Sign-in token
    and the consent page to land on, if the sign-in started from one.

    The start is consumed first and stays consumed whatever happens next, so a
    callback can never be replayed.
    """
    if not state or not binding:
        raise SignInRefusedError("expired")
    async with sessions.begin() as session:
        start = await session.scalar(
            delete(SignInStart)
            .where(
                SignInStart.state_hash == _digest(state),
                SignInStart.binding_hash == _digest(binding),
            )
            .returning(SignInStart)
        )
    if start is None or start.expires_at <= _now():
        raise SignInRefusedError("expired")
    if not code:
        raise SignInRefusedError("failed")
    try:
        claims, id_token = await provider.identity(
            code, start.nonce, start.code_verifier
        )
    except Exception:
        raise SignInRefusedError("failed") from None

    email = claims.get("email")
    if not isinstance(email, str) or claims.get("email_verified") is not True:
        raise SignInRefusedError("unverified")
    if email.lower() not in provider.config.allowed_emails():
        raise SignInRefusedError("not_allowed")

    user_id = await ensure_user(
        sessions,
        issuer=provider.config.oidc_issuer,
        subject=claims["sub"],
        email=email,
        time_zone=start.time_zone,
        units=start.units,
        openrouter=openrouter,
        config=provider.config,
    )
    token = secrets.token_urlsafe(32)
    async with unit_of_work(_actor(user_id), sessions) as session:
        session.add(
            SignIn(
                id=uuid4(),
                user_id=user_id,
                token_hash=_digest(token),
                id_token=id_token,
            )
        )
    return token, start.return_to


async def ensure_user(
    sessions: async_sessionmaker[AsyncSession],
    *,
    issuer: str,
    subject: str,
    email: str,
    time_zone: str,
    units: Units,
    openrouter: OpenRouterKeys,
    config: Settings,
) -> UUID:
    """The User for this issuer and subject, created with a profile if missing.

    Two first sign-ins at once race on `unique (issuer, subject)`; the loser
    reads the winner's row. Any User found without a live profile, such as one
    created by an older release, gets one with this time zone and units. The
    stored email follows the provider's, for the allowlist check. Then
    `model_keys.provision_account_resources` runs. Used by the
    sign-in callback and by `python -m koach.seed_user`.
    """
    new_id = uuid4()
    async with unit_of_work(_actor(new_id), sessions) as session:
        created = await session.scalar(
            insert(User)
            .values(id=new_id, issuer=issuer, subject=subject, email=email)
            .on_conflict_do_nothing(index_elements=["issuer", "subject"])
            .returning(User.id)
        )
    user_id = created
    if user_id is None:
        async with sessions() as session:
            user_id = await session.scalar(
                select(User.id).where(User.issuer == issuer, User.subject == subject)
            )
        assert user_id is not None, "the winning first sign-in has committed"

    async with unit_of_work(_actor(user_id), sessions) as session:
        await session.execute(
            update(User)
            .where(User.id == user_id, User.email != email)
            .values(email=email)
        )
        await session.execute(
            insert(Profile)
            .values(id=uuid4(), user_id=user_id, time_zone=time_zone, units=units)
            .on_conflict_do_nothing(
                index_elements=["user_id"], index_where=Profile.deleted_at.is_(None)
            )
        )
        # The exercise library starts seeded, in the profile's stored units, not
        # this browser's (D4, D8, TRN-1); a User who has it gains none twice.
        stored = await session.scalar(
            select(Profile.units).where(
                Profile.user_id == user_id, Profile.deleted_at.is_(None)
            )
        )
        await ExerciseRepository(session, user_id).seed(seed_unit(stored or units))
    # Per-account resources (ADR 0007): a model key for a User who never had
    # one. It calls OpenRouter, so it runs outside any transaction, and a
    # failure never stops the sign-in.
    await model_keys.provision_account_resources(sessions, user_id, openrouter, config)
    return user_id


async def authenticate(
    sessions: async_sessionmaker[AsyncSession], config: Settings, token: str
) -> CurrentUser | None:
    """The User a Sign-in token belongs to, or None.

    None for an unknown, ended or expired Sign-in, and for a User whose address
    is no longer on the allowlist. Renews the Sign-in's last use.
    """
    async with sessions() as session:
        row = (
            await session.execute(
                select(SignIn.id, SignIn.last_used_at, User.id, User.email)
                .join(User, User.id == SignIn.user_id)
                .where(
                    SignIn.token_hash == _digest(token),
                    SignIn.deleted_at.is_(None),
                    SignIn.last_used_at > func.now() - SIGN_IN_LIFETIME,
                )
            )
        ).one_or_none()
    if row is None:
        return None
    sign_in_id, last_used_at, user_id, email = row
    if email.lower() not in config.allowed_emails():
        return None
    if last_used_at < _now() - RENEW_AFTER:
        async with unit_of_work(_actor(user_id), sessions) as session:
            await session.execute(
                update(SignIn)
                .where(SignIn.id == sign_in_id, SignIn.deleted_at.is_(None))
                .values(last_used_at=func.now())
            )
    return CurrentUser(user_id=user_id, email=email, sign_in_id=sign_in_id)


async def end_sign_in(sessions: async_sessionmaker[AsyncSession], token: str) -> None:
    """End the live Sign-in a token names, if any: a new sign-in replaces it.

    Otherwise switching accounts would leave the old Sign-in valid for 90 days,
    with no way to sign it out from this browser.
    """
    async with sessions() as session:
        row = (
            await session.execute(
                select(SignIn.id, SignIn.user_id).where(
                    SignIn.token_hash == _digest(token), SignIn.deleted_at.is_(None)
                )
            )
        ).one_or_none()
    if row is None:
        return
    async with unit_of_work(_actor(row.user_id), sessions) as session:
        await session.execute(
            update(SignIn)
            .where(SignIn.id == row.id, SignIn.deleted_at.is_(None))
            .values(deleted_at=func.now())
        )


async def sign_out(
    sessions: async_sessionmaker[AsyncSession],
    provider: OIDCProvider,
    actor: Actor,
    sign_in_id: UUID,
    *,
    everywhere: bool = False,
) -> str | None:
    """End this Sign-in, or all of the User's; returns the provider's logout URL.

    Ending a Sign-in sets `deleted_at`, so doing it again changes nothing. The
    person's own, in the browser (`PERSON_ONLY`).
    """
    require_person_in_browser(actor)
    async with unit_of_work(actor, sessions) as session:
        id_token = await session.scalar(
            select(SignIn.id_token).where(
                SignIn.id == sign_in_id, SignIn.user_id == actor.user_id
            )
        )
        ended = update(SignIn).where(
            SignIn.user_id == actor.user_id, SignIn.deleted_at.is_(None)
        )
        if not everywhere:
            ended = ended.where(SignIn.id == sign_in_id)
        await session.execute(ended.values(deleted_at=func.now()))
    try:
        return await provider.end_session_url(id_token)
    except (httpx.HTTPError, ValueError):
        return None


async def profile_of(
    sessions: async_sessionmaker[AsyncSession], actor: Actor
) -> Profile | None:
    """The signed-in person's profile, for `/api/auth/me` (`PERSON_ONLY`)."""
    require_person_in_browser(actor)
    async with sessions() as session:
        return await session.scalar(
            select(Profile).where(
                Profile.user_id == actor.user_id, Profile.deleted_at.is_(None)
            )
        )
