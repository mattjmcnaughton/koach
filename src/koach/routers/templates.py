"""Workout templates (T14): the person's, from the browser.

Agents reach the same services through the tool catalog
(services/tools/templates.py). Units are converted here going in (D9);
responses are metric.
"""

from collections.abc import Mapping
from uuid import UUID

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.domain.percent_load import PercentLoad
from koach.dtos.templates import (
    SetTargetIn,
    SetTargetOut,
    TemplateEdit,
    TemplateExerciseOut,
    TemplateIn,
    TemplateOut,
    TemplatesOut,
    WorkoutExerciseIn,
)
from koach.dtos.training_maxes import ResolvedLoadOut
from koach.middleware import request_id
from koach.models.templates import SetTargetRow
from koach.services import templates
from koach.services.auth import CurrentUser
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["templates"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


def _target(t: SetTargetIn):
    return templates.target_in(
        set_type=t.set_type,
        reps_min=t.reps_min,
        reps_max=t.reps_max,
        amrap=t.amrap,
        duration_seconds=t.duration_seconds,
        distance=None if t.distance is None else (t.distance.value, t.distance.unit),
        load=None if t.load is None else (t.load.value, t.load.unit),
        load_percent=t.load_percent,
        rest_seconds=t.rest_seconds,
        pace=None
        if t.pace is None
        else (t.pace.min_seconds, t.pace.max_seconds, t.pace.unit),
        label=t.label,
    )


def exercises_in(given: list[WorkoutExerciseIn]) -> list[templates.ExerciseTargets]:
    return [
        templates.ExerciseTargets(e.exercise_id, [_target(t) for t in e.sets])
        for e in given
    ]


def set_target_out(
    row: SetTargetRow, loads: Mapping[UUID, PercentLoad]
) -> SetTargetOut:
    """A set target, with its resolved load when it is a percentage (TRN-7)."""
    out = SetTargetOut.model_validate(row, from_attributes=True)
    if (resolved := loads.get(row.id)) is not None:
        out.resolved = ResolvedLoadOut.model_validate(resolved, from_attributes=True)
    return out


def template_out(found: templates.Template) -> TemplateOut:
    t = found.template
    return TemplateOut(
        id=t.id,
        name=t.name,
        activity_type=t.activity_type,
        created_at=t.created_at,
        focus_goal_id=found.goals.focus_goal_id,
        goal_ids=list(found.goals.goal_ids),
        exercises=[
            TemplateExerciseOut(
                id=e.row.id,
                exercise_id=e.row.exercise_id,
                sets=[set_target_out(s, found.loads) for s in e.sets],
            )
            for e in found.exercises
        ],
    )


@router.get("/templates")
async def read_templates(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> TemplatesOut:
    """The User's workout templates by name, each with its set targets."""
    response.headers["Cache-Control"] = "no-store"
    found = await templates.list_templates(sessions, user.user_id)
    return TemplatesOut(templates=[template_out(t) for t in found])


@router.get("/templates/{template_id}")
async def read_template(
    template_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> TemplateOut:
    response.headers["Cache-Control"] = "no-store"
    return template_out(
        await templates.get_template(sessions, user.user_id, template_id)
    )


@router.post("/templates")
async def create_template(
    body: TemplateIn, user: CurrentUserDep, sessions: Sessions
) -> TemplateOut:
    """Create a template with its whole exercise and set list (TRN-3)."""
    created = await templates.create_template(
        sessions,
        _person(user),
        template_id=body.id,
        name=body.name,
        activity_type=body.activity_type,
        exercises=exercises_in(body.exercises),
        focus_goal_id=body.focus_goal_id,
        goal_ids=body.goal_ids,
    )
    return template_out(created)


@router.patch("/templates/{template_id}")
async def edit_template(
    template_id: UUID, body: TemplateEdit, user: CurrentUserDep, sessions: Sessions
) -> TemplateOut:
    """Set what is given; `exercises` replaces the whole list (D3).

    Workouts already planned from it keep their own copy (TRN-4).
    """
    edited = await templates.edit_template(
        sessions,
        _person(user),
        template_id,
        name=body.name,
        activity_type=body.activity_type,
        exercises=None if body.exercises is None else exercises_in(body.exercises),
        focus_goal_id=body.focus_goal_id
        if "focus_goal_id" in body.model_fields_set
        else templates.KEEP,
        goal_ids=body.goal_ids,
    )
    return template_out(edited)


@router.delete("/templates/{template_id}", status_code=204)
async def remove_template(
    template_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Remove a template; removing it again changes nothing."""
    await templates.remove_template(sessions, _person(user), template_id)
