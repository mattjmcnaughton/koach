"""Catalog tools for workout templates (T14, ADR 0008).

One tool per API operation, each calling the service that operation calls, so
an agent can do with templates whatever the person can. Writes go through
`call_tool`, so the agent mode applies (Read only refuses them) and the audit
log names the agent. A create takes its ID from the Turn and position, so a
repeated call creates once (constitution 3.4).

Templates hold intentions, not measurements, so they carry no estimate marks.
A load is absolute or a percentage (TRN-7, T47); a percentage target's reply
carries `resolved`, its load as of today for a template or the workout's date
for a plan. Replies are metric: loads in kg, distances in metres, times in seconds. A
template's name, which the person wrote, reaches the model as `UntrustedText`
(constitution 4.3). A tool call's `result` keeps references only.
"""

from collections.abc import Mapping
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from koach.domain.percent_load import Basis, PercentLoad
from koach.domain.set_targets import LoadKind, SegmentLabel
from koach.domain.training import ActivityType, DistanceUnit, SetType
from koach.domain.training_digest import Shown, target_text
from koach.models.templates import SetTargetRow
from koach.services import templates
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolInputError,
    ToolOutcome,
    UntrustedText,
)
from koach.services.tools.training import DistanceArg, LoadArg
from koach.services.training_digest import shown_for

# --- shared shapes ------------------------------------------------------------


class PaceArg(ToolInput):
    """Seconds per unit: 7:35–7:45/mi is min 455, max 465, unit mi."""

    min_seconds: Decimal = Field(gt=0, le=3600, max_digits=12, decimal_places=6)
    max_seconds: Decimal = Field(gt=0, le=3600, max_digits=12, decimal_places=6)
    unit: DistanceUnit = "km"


class SetTargetArg(ToolInput):
    """One intended set. Give reps, a time or a distance, as the exercise is
    measured: exact reps as reps_min = reps_max, a range as reps_min < reps_max,
    or amrap for as many as possible. A load is `load` with its unit, or
    `load_percent` of the training max (or, without one, the estimated one-rep
    max) for a reps exercise that is not bodyweight plus added; not both. A
    run's segments are sets of the Run exercise: each a distance, or a time for
    a jog, with an optional `pace` range (the faster first) and a `label`."""

    set_type: SetType = "working"
    reps_min: int | None = Field(default=None, ge=1, le=1000)
    reps_max: int | None = Field(default=None, ge=1, le=1000)
    amrap: bool = False
    duration_seconds: int | None = Field(default=None, ge=1, le=86_400)
    distance: DistanceArg | None = None
    load: LoadArg | None = None
    load_percent: Decimal | None = Field(
        default=None, gt=0, le=100, max_digits=8, decimal_places=4
    )
    rest_seconds: int | None = Field(default=None, ge=0, le=86_400)
    pace: PaceArg | None = None
    label: SegmentLabel | None = None


class ExerciseTargetsArg(ToolInput):
    exercise_id: UUID
    sets: list[SetTargetArg] = Field(min_length=1, max_length=30)


def exercise_targets(
    given: list[ExerciseTargetsArg],
) -> list[templates.ExerciseTargets]:
    return [
        templates.ExerciseTargets(
            e.exercise_id,
            [
                templates.target_in(
                    set_type=s.set_type,
                    reps_min=s.reps_min,
                    reps_max=s.reps_max,
                    amrap=s.amrap,
                    duration_seconds=s.duration_seconds,
                    distance=None
                    if s.distance is None
                    else (s.distance.value, s.distance.unit),
                    load=None if s.load is None else (s.load.value, s.load.unit),
                    load_percent=s.load_percent,
                    rest_seconds=s.rest_seconds,
                    pace=None
                    if s.pace is None
                    else (s.pace.min_seconds, s.pace.max_seconds, s.pace.unit),
                    label=s.label,
                )
                for s in e.sets
            ],
        )
        for e in given
    ]


class ResolvedLoadReply(BaseModel):
    basis: Basis | None
    basis_kg: Decimal | None
    load_kg: Decimal | None


class SetTargetReply(BaseModel):
    # What a recorded set names in `set_target_id` (T73).
    id: UUID
    set_type: SetType
    reps_min: int | None
    reps_max: int | None
    amrap: bool
    duration_seconds: int | None
    distance_m: Decimal | None
    load_kind: LoadKind | None
    load_kg: Decimal | None
    load_percent: Decimal | None
    rest_seconds: int | None
    # A segment's pace range in seconds per km, and its label (T73).
    pace_min_s_per_km: Decimal | None = None
    pace_max_s_per_km: Decimal | None = None
    label: SegmentLabel | None = None
    # A percentage target's load in kg and its basis; all null when unknown.
    resolved: ResolvedLoadReply | None = None
    # The target in the person's units, as "5 @ 255 lb" or "1 mi @
    # 7:45–8:00/mi"; quote this, not the metric fields.
    shown: str | None = None


def set_target_reply(
    row: SetTargetRow,
    loads: Mapping[UUID, PercentLoad],
    exercise_id: UUID | None = None,
    shown: Shown | None = None,
) -> SetTargetReply:
    reply = SetTargetReply.model_validate(row, from_attributes=True)
    if shown is not None and exercise_id is not None:
        reply.shown = target_text(
            row, shown.loads.get(exercise_id, "kg"), shown.distance
        )
    if (found := loads.get(row.id)) is not None:
        reply.resolved = ResolvedLoadReply.model_validate(found, from_attributes=True)
    return reply


class ExerciseTargetsReply(BaseModel):
    exercise_id: UUID
    sets: list[SetTargetReply]


class TemplateExerciseReply(ExerciseTargetsReply):
    # The template's exercise: a progression rule's scope (T50).
    id: UUID


class TemplateReply(BaseModel):
    id: UUID
    name: UntrustedText
    activity_type: ActivityType
    exercises: list[TemplateExerciseReply]
    # The goals its workouts count toward, the focus first (T72).
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] = Field(default_factory=list)


def _template(found: templates.Template, shown: Shown | None = None) -> TemplateReply:
    return TemplateReply(
        id=found.template.id,
        name=found.template.name,
        activity_type=found.template.activity_type,
        focus_goal_id=found.goals.focus_goal_id,
        goal_ids=list(found.goals.goal_ids),
        exercises=[
            TemplateExerciseReply(
                id=e.row.id,
                exercise_id=e.row.exercise_id,
                sets=[
                    set_target_reply(s, found.loads, e.row.exercise_id, shown)
                    for s in e.sets
                ],
            )
            for e in found.exercises
        ],
    )


def _written(found: templates.Template) -> ToolOutcome:
    return ToolOutcome(
        reply=_template(found), result={"template_id": str(found.template.id)}
    )


# --- reads ----------------------------------------------------------------------


class ListTemplatesIn(ToolInput):
    pass


class TemplatesReply(BaseModel):
    templates: list[TemplateReply]


async def _list_templates(context: ToolCallContext, _: ListTemplatesIn) -> ToolOutcome:
    shown = await shown_for(context.sessions, context.actor.user_id)
    found = await templates.list_templates(context.sessions, context.actor.user_id)
    return ToolOutcome(
        reply=TemplatesReply(templates=[_template(t, shown) for t in found]),
        result={"read": "templates"},
    )


class ReadTemplateIn(ToolInput):
    template_id: UUID


async def _read_template(context: ToolCallContext, body: ReadTemplateIn) -> ToolOutcome:
    found = await templates.get_template(
        context.sessions, context.actor.user_id, body.template_id
    )
    return ToolOutcome(
        reply=_template(
            found, await shown_for(context.sessions, context.actor.user_id)
        ),
        result={"read": "template", "template_id": str(body.template_id)},
    )


# --- writes ---------------------------------------------------------------------


class CreateTemplateIn(ToolInput):
    """`goal_ids` are goals its workouts count toward; `focus_goal_id` is the
    one it is mainly for, counted toward too."""

    name: str = Field(min_length=1, max_length=80)
    activity_type: ActivityType
    exercises: list[ExerciseTargetsArg] = Field(default_factory=list, max_length=50)
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] = Field(default_factory=list, max_length=50)


async def _create_template(
    context: ToolCallContext, body: CreateTemplateIn
) -> ToolOutcome:
    return _written(
        await templates.create_template(
            context.sessions,
            context.actor,
            template_id=context.derived_id(),
            name=body.name,
            activity_type=body.activity_type,
            exercises=exercise_targets(body.exercises),
            focus_goal_id=body.focus_goal_id,
            goal_ids=body.goal_ids,
        )
    )


class EditTemplateIn(ToolInput):
    """Set what is given; `exercises` and `goal_ids`, when given, replace the
    whole list. `focus_goal_id` null clears the focus."""

    template_id: UUID
    name: str | None = Field(default=None, min_length=1, max_length=80)
    activity_type: ActivityType | None = None
    exercises: list[ExerciseTargetsArg] | None = Field(default=None, max_length=50)
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] | None = Field(default=None, max_length=50)


async def _edit_template(context: ToolCallContext, body: EditTemplateIn) -> ToolOutcome:
    for name in ("name", "activity_type", "exercises", "goal_ids"):
        if name in body.model_fields_set and getattr(body, name) is None:
            raise ToolInputError(f"{name} can't be null.")
    return _written(
        await templates.edit_template(
            context.sessions,
            context.actor,
            body.template_id,
            name=body.name,
            activity_type=body.activity_type,
            exercises=None
            if body.exercises is None
            else exercise_targets(body.exercises),
            focus_goal_id=body.focus_goal_id
            if "focus_goal_id" in body.model_fields_set
            else templates.KEEP,
            goal_ids=body.goal_ids,
        )
    )


class RemoveTemplateIn(ToolInput):
    template_id: UUID


class RemovedReply(BaseModel):
    template_id: UUID
    removed: bool


async def _remove_template(
    context: ToolCallContext, body: RemoveTemplateIn
) -> ToolOutcome:
    await templates.remove_template(context.sessions, context.actor, body.template_id)
    return ToolOutcome(
        reply=RemovedReply(template_id=body.template_id, removed=True),
        result={"removed": str(body.template_id), "kind": "template"},
    )


TEMPLATE_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="list_templates",
        description=(
            "The person's workout templates, each with its exercises and set "
            "targets in order. Loads in kg, distances in metres, times in seconds."
        ),
        operation="GET /api/templates",
        input=ListTemplatesIn,
        run=_list_templates,
        writes=False,
    ),
    CatalogTool(
        name="read_template",
        description="One workout template with its exercises and set targets.",
        operation="GET /api/templates/{template_id}",
        input=ReadTemplateIn,
        run=_read_template,
        writes=False,
    ),
    CatalogTool(
        name="create_template",
        description=(
            "Create a workout template as the person asked: a name, an activity "
            "type and, for strength work, its exercises in order, each with its "
            "set targets. Use exercise IDs from list_exercises. Percentage loads "
            "aren't available yet: give the load itself. Give the goals its "
            "workouts count toward (goal IDs from read_season) and its focus, "
            "if the person said."
        ),
        operation="POST /api/templates",
        input=CreateTemplateIn,
        run=_create_template,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="edit_template",
        description=(
            "Change a workout template as the person asked. `exercises` replaces "
            "the whole list of exercises and set targets, so send all of them; "
            "`goal_ids` replaces the goals it counts toward. Workouts already "
            "planned from it keep their own copy."
        ),
        operation="PATCH /api/templates/{template_id}",
        input=EditTemplateIn,
        run=_edit_template,
        writes=True,
    ),
    CatalogTool(
        name="remove_template",
        description=(
            "Remove a workout template the person asked you to remove. Workouts "
            "already planned from it keep their copy."
        ),
        operation="DELETE /api/templates/{template_id}",
        input=RemoveTemplateIn,
        run=_remove_template,
        writes=True,
        deletes=True,
    ),
)
