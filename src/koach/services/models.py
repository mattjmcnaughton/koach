"""The one model seam: resolves each role's model (ADR 0003, constitution 4.4).

Agents bind no model; the service that runs an agent passes
`resolve_model(role)`. This is the only module that imports a provider SDK,
and nothing on the app's startup path imports it.
"""

from functools import cache

from pydantic_ai.models import Model
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.openrouter import OpenRouterProvider

from koach.config import STUB_MODEL, ModelRole, settings
from koach.services.models_stub import stub_model


def resolve_model(role: ModelRole) -> Model:
    """The model configured for `role`: the stub, or an OpenRouter model.

    Configuration has already refused a model outside the allowlist and the
    stub in production. Building a model makes no request.
    """
    name = settings.model_for(role)
    if name == STUB_MODEL:
        return stub_model()
    return OpenRouterModel(name, provider=_provider())


@cache
def _provider() -> OpenRouterProvider:
    # One provider owns the HTTP connection pool for every model. The key is
    # read here, so it is never an argument or a cache key.
    return OpenRouterProvider(api_key=settings.openrouter_api_key.get_secret_value())
