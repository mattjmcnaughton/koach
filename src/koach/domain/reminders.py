"""When a reminder is due, and what it says (T79, plan 4.4).

Pure, with no I/O: `services/reminders.py` reads the plan and the log and
asks these. Two reminders, each sent only when something is actually missing:

- **Workout**, at the person's workout time: a workout on today's plan with no
  outcome. One started and not finished isn't done either, so it is named as
  still in progress. An off day, planned rest, or a workout skipped or
  recorded sends nothing.
- **Logging**, at the logging time: no meal today, or a daily habit with
  nothing recorded. When everything is in, nothing is sent.

Copy is calm: it names what is open and never counts a streak or scolds
(constitution, product brief). Tapping a reminder opens Today.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Literal

ReminderKind = Literal["workout", "logging"]
REMINDER_KINDS: tuple[ReminderKind, ...] = ("workout", "logging")
# How a claimed reminder ended, stored in `reminder_sends.outcome`.
SendOutcome = Literal["delivered", "gone", "error", "disabled", "nothing_due"]

# A reminder more than this late, after a deploy or a pause, is dropped.
LATE = timedelta(hours=2)
# How long a push service keeps trying to reach a phone that's off.
TTL = int(LATE.total_seconds())
# Names shown before "and N more", so the lock screen stays short.
NAMED = 3


def due(at: time | None, local_now: datetime) -> bool:
    """`at` has passed today, at most `LATE` ago; never past local midnight.

    `local_now` is aware, in the profile's zone, so a DST change shifts the
    time with the clock on the wall.
    """
    if at is None:
        return False
    start = datetime.combine(local_now.date(), at, tzinfo=local_now.tzinfo)
    return start <= local_now < start + LATE


@dataclass(frozen=True)
class PushMessage:
    """One notification: its lock-screen text and where a tap goes."""

    kind: ReminderKind
    body: str
    tag: str
    target: str = "/today"
    title: str = "Koach"

    def payload(self, origin: str) -> dict:
        """The declarative Web Push format, which the service worker also reads."""
        return {
            "web_push": 8030,
            "notification": {
                "title": self.title,
                "body": self.body,
                "navigate": origin.rstrip("/") + self.target,
                "tag": self.tag,
                "lang": "en",
            },
        }


def _listed(names: Sequence[str]) -> str:
    """ "A", "A and B", "A, B and C", "A, B, C and 2 more"."""
    shown = list(names[:NAMED])
    rest = len(names) - len(shown)
    if rest:
        shown.append(f"{rest} more")
    if len(shown) == 1:
        return shown[0]
    return ", ".join(shown[:-1]) + " and " + shown[-1]


@dataclass(frozen=True)
class OpenWorkout:
    """A workout on today's plan with no outcome."""

    name: str
    in_progress: bool = False


def workout_message(
    local_date: str, workouts: Sequence[OpenWorkout]
) -> PushMessage | None:
    """ "Upper A is still on today's plan.", or None when nothing is open."""
    planned = [w.name for w in workouts if not w.in_progress]
    started = [w.name for w in workouts if w.in_progress]
    lines = []
    if planned:
        verb = "is" if len(planned) == 1 else "are"
        lines.append(f"{_listed(planned)} {verb} still on today's plan.")
    # A person has at most one workout in progress (T74).
    for name in started:
        lines.append(f"{name} is still in progress. Finish it when you're done.")
    if not lines:
        return None
    return PushMessage("workout", " ".join(lines), f"workout-{local_date}")


def logging_message(
    local_date: str, *, no_meals: bool, habits: Sequence[str]
) -> PushMessage | None:
    """ "Nothing logged for food today · protein and steps not recorded.", or None."""
    parts = []
    if no_meals:
        parts.append("Nothing logged for food today")
    if habits:
        parts.append(f"{_listed(habits)} not recorded")
    if not parts:
        return None
    return PushMessage("logging", " · ".join(parts) + ".", f"logging-{local_date}")
