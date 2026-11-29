"""Profile tools: read it, and change it (T10, T28, T44, ADR 0008).

`edit_profile` is `PATCH /api/profile`: an agent may change the units, the
time zone and the calorie inputs as the person can, as the agent mode allows.
Changing the zone or units moves no entry's date or value (constitution 6.1,
6.2). The agent mode, API keys, the model key and Delete all my data stay on
`PERSON_ONLY`.
"""

from koach.dtos.profile import ProfileIn, profile_out
from koach.services.profile import get_profile, update_profile
from koach.services.tools import CatalogTool, ToolCallContext, ToolInput, ToolOutcome


class ReadProfileIn(ToolInput):
    pass


async def _read_profile(context: ToolCallContext, _: ReadProfileIn) -> ToolOutcome:
    profile = await get_profile(context.sessions, context.actor.user_id)
    return ToolOutcome(reply=profile_out(profile), result={"read": "profile"})


class EditProfileIn(ToolInput, ProfileIn):
    """The fields to change; one left out keeps its value."""


async def _edit_profile(context: ToolCallContext, body: EditProfileIn) -> ToolOutcome:
    profile = await update_profile(
        context.sessions,
        context.actor,
        time_zone=body.time_zone,
        units=body.units,
        calorie_inputs=body.calorie_changes(),
    )
    return ToolOutcome(reply=profile_out(profile), result={"edited": "profile"})


PROFILE_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="read_profile",
        description=(
            "The person's profile: their time zone, the units they see, the "
            "agent mode, which says whether you may write, and the inputs of the "
            "calorie calculations (birth date, sex, height in cm, activity level, "
            "calorie aim), each null until set."
        ),
        operation="GET /api/profile",
        input=ReadProfileIn,
        run=_read_profile,
        writes=False,
    ),
    CatalogTool(
        name="edit_profile",
        description=(
            "Change the person's time zone (an IANA name such as America/New_York), "
            "the units they see (metric or us), or a calorie input, as they asked: "
            "birth_date, sex (female or male), height ({value, unit} in cm or in; "
            "5 ft 11 in is 71 in), activity_level (sedentary, lightly_active, "
            "moderately_active, very_active, extra_active) or calorie_aim (kcal a "
            "day from -2000 to 2000, such as -500). Leave a field out to keep it; "
            "null clears a calorie input. No entry's date or value moves."
        ),
        operation="PATCH /api/profile",
        input=EditProfileIn,
        run=_edit_profile,
        writes=True,
    ),
)
