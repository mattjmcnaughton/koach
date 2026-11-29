"""Profile tools: read it, and change its time zone and units (T10, T28, ADR 0008).

`edit_profile` is `PATCH /api/profile`: an agent may change the units and the
time zone as the person can, as the agent mode allows. Changing either moves no
entry's date or value (constitution 6.1, 6.2). The agent mode, API keys, the
model key and Delete all my data stay on `PERSON_ONLY`.
"""

from koach.dtos.auth import ProfileOut
from koach.dtos.profile import ProfileIn
from koach.models.profiles import Profile
from koach.services.profile import get_profile, update_profile
from koach.services.tools import CatalogTool, ToolCallContext, ToolInput, ToolOutcome


def _reply(profile: Profile) -> ProfileOut:
    """The API's profile response."""
    return ProfileOut(
        time_zone=profile.time_zone,
        units=profile.units,
        agent_mode=profile.agent_mode,
    )


class ReadProfileIn(ToolInput):
    pass


async def _read_profile(context: ToolCallContext, _: ReadProfileIn) -> ToolOutcome:
    profile = await get_profile(context.sessions, context.actor.user_id)
    return ToolOutcome(reply=_reply(profile), result={"read": "profile"})


class EditProfileIn(ToolInput, ProfileIn):
    """The fields to change; one left out keeps its value."""


async def _edit_profile(context: ToolCallContext, body: EditProfileIn) -> ToolOutcome:
    profile = await update_profile(
        context.sessions, context.actor, time_zone=body.time_zone, units=body.units
    )
    return ToolOutcome(reply=_reply(profile), result={"edited": "profile"})


PROFILE_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="read_profile",
        description=(
            "The person's profile: their time zone, the units they see, and the "
            "agent mode, which says whether you may write."
        ),
        operation="GET /api/profile",
        input=ReadProfileIn,
        run=_read_profile,
        writes=False,
    ),
    CatalogTool(
        name="edit_profile",
        description=(
            "Change the person's time zone (an IANA name such as America/New_York) "
            "or the units they see (metric or us), as they asked. No entry's date "
            "or value moves: stored values stay metric."
        ),
        operation="PATCH /api/profile",
        input=EditProfileIn,
        run=_edit_profile,
        writes=True,
    ),
)
