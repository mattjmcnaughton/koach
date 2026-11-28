"""The User's one live profile (TDD 5.1)."""

from koach.models.profiles import Profile
from koach.repositories.base import UserRepository


class ProfileRepository(UserRepository[Profile]):
    model = Profile

    async def current(self) -> Profile | None:
        return await self.session.scalar(self.select())
