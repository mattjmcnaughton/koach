"""The User's API keys (T21, TDD 8a)."""

from koach.models.api_keys import ApiKey
from koach.repositories.base import UserRepository


class ApiKeyRepository(UserRepository[ApiKey]):
    model = ApiKey
