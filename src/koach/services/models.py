"""The one model seam: resolves each role's model (ADR 0003, constitution 4.4).

Agents bind no model; the service that runs an agent passes
`resolve_model(role, key)`, where `key` is the calling User's model key from
`services.model_keys.key_for` (ADR 0007). There is no operator key, so a real
model is never built without the User's key, and every model is routed only
to OpenRouter's zero-data-retention endpoints. This is the only module that
imports a provider SDK, and nothing on the app's startup path imports it.
"""

import hashlib

from pydantic import SecretStr
from pydantic_ai.models import Model
from pydantic_ai.models.openrouter import OpenRouterModel, OpenRouterModelSettings
from pydantic_ai.providers.openrouter import OpenRouterProvider

from koach.config import STUB_MODEL, ModelRole, settings
from koach.services.models_stub import stub_model

# One model per active key and model; past this, the cache starts over.
MAX_CACHED = 64
_cache: dict[tuple[str, str], OpenRouterModel] = {}


class ModelKeyRequiredError(Exception):
    """The User has no OpenRouter key, so a real model cannot run for them."""


def resolve_model(role: ModelRole, key: SecretStr | None) -> Model:
    """The model configured for `role`, billed to the User whose `key` it is.

    The stub needs no key. Configuration has already refused a model outside
    the allowlist and the stub in production. Building a model makes no request.
    """
    name = settings.model_for(role)
    if name == STUB_MODEL:
        return stub_model()
    # Never build without a key: the provider would read OPENROUTER_API_KEY
    # from the environment and bill whoever owns it.
    if key is None or not key.get_secret_value():
        raise ModelKeyRequiredError("Add your OpenRouter key to use the agent.")
    secret = key.get_secret_value()
    # Cached by the key's digest, so the key itself is never a cache key, and
    # each User's model keeps one HTTP connection pool.
    cached = (name, hashlib.sha256(secret.encode()).hexdigest())
    model = _cache.get(cached)
    if model is None:
        if len(_cache) >= MAX_CACHED:
            _cache.clear()
        model = OpenRouterModel(
            name,
            provider=OpenRouterProvider(api_key=secret),
            # Only endpoints that keep nothing and train on nothing (ADR 0007).
            settings=OpenRouterModelSettings(
                openrouter_provider={"zdr": True, "data_collection": "deny"}
            ),
        )
        _cache[cached] = model
    return model
