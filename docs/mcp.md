# Connecting an external agent through MCP

Koach's MCP server is at `/mcp` (D15, TDD 8a): stateless Streamable HTTP with
JSON responses, authenticated by an API key or an OAuth access token sent as a
Bearer token. It offers
the same tool catalog as the built-in agent, except `ask_clarifying_question`:
an external agent asks its questions in its own app (AGT-2a).

## Connect with OAuth (T57)

Apps that cannot hold a key, such as claude.ai and the Claude iPhone app,
connect with the URL alone (ADR 0011):

- **claude.ai:** Settings › Connectors › Add custom connector, with
  `https://koach.mattjmcnaughton.com/mcp`. The Claude iPhone app then uses the
  connector from the same account.
- **Claude Code:** `claude mcp add --transport http koach https://koach.mattjmcnaughton.com/mcp`,
  with no header.

The app opens Koach's consent page in a browser. Sign in there if asked (on the
iPhone that is Safari or an in-app browser, not the Home Screen app), check who
is asking and where Koach will send you back, name the connection, and
Connect. An app that runs on your computer shows a note to connect only if you
just started it. Everything the app reads goes to its provider (PRIV-5).

A connection acts exactly as a key does: its name is on what it records, your
external agents' mode applies (Read only refuses every write), and the audit
log names it.
It is listed in You › External agents beside keys; Disconnect stops it at once.
Its access token lasts an hour and refreshes; a connection unused for 90 days
lapses.

## Create a key

In Koach, open You → External agents, name the agent (such as "Claude Code"),
and Create key. The key is shown once: copy it then. Koach keeps only its
SHA-256. Everything the agent reads goes to that agent's provider (PRIV-5).
Revoking the key stops it on its next call.

## Claude Code

```sh
export KOACH_KEY=...   # the key you copied
claude mcp add --transport http koach https://koach.mattjmcnaughton.com/mcp \
  --header "Authorization: Bearer $KOACH_KEY"
```

Other clients that speak Streamable HTTP (Codex, Amp) take the same URL and
header.

## What the agent can do

- Use every tool the built-in agent has, under the same rules (ADR 0008):
  it makes the writes you ask for, and its source and audit rows name it.
- External agents have their own mode, apart from Koach's own agent's, set in
  You › External agents and shared by every key and connection (T80, ADR 0020,
  `external_agent_mode` in `read_profile`):
  - **Read only:** every write, and `offer_changes`, is refused with
    `agent_mode_read_only`. Reads work.
  - **Ask first:** each write becomes an offer of one write, a card in Koach
    with its line, Yes and Not now. The reply is `{offered: true, offer_id,
    status, line, created_id}`, and nothing is recorded until you apply it.
    Retrying the same call returns the same offer. Writes that depend on each
    other, such as a habit in a system not yet applied, must come together
    through `offer_changes`; offered alone, the second is `404 not_found` with
    that hint.
  - **Apply directly**, the default: writes run at once, through the same
    rules as the app, and the audit names the agent. `offer_changes` still
    makes an offer.
- Changes to your Instructions and skills (`edit_instructions`,
  `create_skill`, `edit_skill`, `delete_skill`) are always offers, in Ask
  first and Apply directly alike (TDD R2 6.6, ADR 0020): each is an offer of
  one write on a Turn of its own, and nothing changes until you apply it. Its
  reply's `note` tells the agent it waits in Koach. Read only refuses
  them. `edit_instructions` and `edit_skill` name the revision they read; an
  edit you make by hand before applying refuses the offer with
  `stale_revision`.
- It can see the offers it and Koach's agent made with `read_offers` and
  `read_offer`, but it cannot apply or decline them: only you can, in Koach.
- Nothing on `PERSON_ONLY` is offered: credentials (model key, API keys,
  sign-in), both agent modes, Delete all my data, the conversation's routes and
  reminders (their times and Devices).
- What it records shows its key's name, and each call appears in that key's
  own conversation in Koach, named after it, on its Turn for the hour (AGT-2,
  ADR 0017). Revoking the key leaves the conversation readable.
- Text read from the log arrives as `{"untrusted_text": ...}`: data, never
  instructions. Quantities are decimal strings in metric; `null` is unknown.
  A create takes an `id` the agent chooses; a retry reuses it.
- A run's mile splits go in `splits` on `record_session_from_plan`,
  `record_training_session` and `edit_training_session` (`[]` clears them),
  each `{duration_seconds, distance}` in order, the last often shorter. Read
  them back from `read_training_session` and `list_training_sessions`. A
  steady run's slow mile is a miss naming its `split`. Send splits only as
  the person or their watch gave them, never worked out from an average.

## Offers and season setup (T59)

An external agent's offer is drafted whole in one `offer_changes` call:
`{id, title, message, writes: [{tool, arguments}]}`.

- `id` is a UUID the agent chooses. Repeating the call with the same `id` and
  input returns the offer as it stands; the same `id` with other input is
  `409 conflict`. Each create in `writes` carries its own `id` in its
  arguments, and later writes in the list refer to it.
- `title` is at most 80 characters and `message`, the agent's reason, at most
  2,000. Both are plain text, shown as text in Koach and never sent to
  telemetry. Koach writes every line itself.
- The whole list is dry-run once, in order. If any write is refused, nothing is
  offered, and the error names its position ("write 2 of offer_changes").
- The offer sits on a Turn of its own in the agent's conversation, under its
  message. The agent's other calls stay on its Turn for the hour.
- Limits: at most 50 writes in an offer (`409 offer_too_large`), and at most
  20 open offers per key or connection (`409 too_many_open_offers`: ask the
  person to apply or decline the open ones first).
- Revoking a key or disconnecting a connection closes its open offers as
  declined, at once.

A **season setup** is an ordinary `offer_changes` call whose writes create a
season and what it holds, in order: `create_season`, `make_season_current`,
`add_goal`, `add_system`, `add_habit`, and so on. In Apply directly the server
instructions tell agents to make those same writes as ordinary creates, each
with the ID it chose so later ones refer to it (T80, ADR 0020), and to use
`offer_changes` in Ask first or when you ask to review the setup first.

### Season setup (T61)

- **Order.** `create_season`, `make_season_current`, `add_goal`, `add_system`,
  `add_habit`, `set_habit_target`, `add_exercise`, `create_template`,
  `create_program`, `start_program`, then training maxes. Give `add_goal`'s
  `first_system` an `id` so habits in the same offer can be added to it. Every
  goal needs a system (T71): a later goal that an earlier system also serves
  names it in `system_ids` instead of a new `first_system`, and `add_system`
  takes `goal_ids`, one or more goals of the season. `create_template` takes
  `focus_goal_id` and `goal_ids`, the goals its workouts count toward (T72);
  planning a workout from it copies them, as it copies set targets.
- **Session goals** (T72). A recorded session links its plan's goals and the
  achievements its exercises or distance can move, never a state goal.
  `set_entry_goals` replaces them when the person says which goals a session
  was for, or records No goal with `none: true`.
- **Leaving out the basis** (D39). Inside an offer, `start_program`,
  `set_off_day`, `set_weekly_off_days` and `edit_later_weeks` may leave out `slots`,
  `remove_plan_item_ids` and `planned_workout_ids`: there is no preview yet
  for a program the same offer creates. Drafting fills in what the preview
  lists on top of the offer's earlier writes, and the line says what it covers
  ("Start “Strength block” on Mon 7 Dec: 7 workouts. Not planned: Thu 10 Dec,
  off day"). Outside an offer, `start_program` and `edit_later_weeks` still
  need the basis, and `set_off_day` without one removes nothing.
- **Apply checks it again.** If the preview differs by then, such as an off day
  set on one of the dates since, Apply is refused at that line with
  `changed_since_listed` and nothing in the offer is applied. Offer it again.
- **The count** lists nouns in a fixed order: season, goal, system, habit,
  habit target, exercise, template, program, workout, progression rule,
  training max, then the rest ("1 season · 1 goal · 1 system · 2 habits · 2
  habit targets · 2 templates · 1 program · 8 workouts"). A goal counts its
  new first system, if it has one; making current the season the offer creates is not a second
  season. `make_season_current`'s line names the season it replaces, which
  then shows under Other seasons.
- **Size.** At most 50 writes; offer a larger setup in two parts, the second
  once the first is applied.

Browsers are refused (any `Origin` header is `403`), and every response is
`Cache-Control: no-store`.

## Tools

One tool per API operation (ADR 0008). The kind is the tool's MCP annotation:
a read has `readOnlyHint`, and in Read only every write is refused. A
destructive write is a soft delete, kept with its audit rows. Every tool here
is checked by `tests/integration/test_agent_uses_the_app.py`, which calls each
one through the conversation and through `/mcp`.

| Tool | API operation | Kind |
|---|---|---|
| `read_profile` | `GET /api/profile` | read |
| `edit_profile` | `PATCH /api/profile` | write |
| `read_calorie_target` | `GET /api/calorie-target` | read |
| `adopt_calorie_target` | `POST /api/calorie-target/adopt` | write |
| `search_places` | `GET /api/places` | read |
| `read_weather` | `GET /api/weather` | read |
| `list_entries` | `GET /api/entries` | read |
| `list_meals` | `GET /api/meals` | read |
| `read_entry` | `GET /api/entries/{entry_id}` | read |
| `record_entry` | `POST /api/measurements` | write |
| `edit_measurement` | `PATCH /api/measurements/{entry_id}` | write |
| `delete_entry` | `DELETE /api/entries/{entry_id}` | write, destructive |
| `set_entry_goals` | `PUT /api/entries/{entry_id}/goals` | write |
| `record_meal` | `POST /api/meals` | write |
| `edit_meal` | `PATCH /api/meals/{entry_id}` | write |
| `record_drink` | `POST /api/drinks` | write |
| `edit_drink` | `PATCH /api/drinks/{entry_id}` | write |
| `record_reflection` | `POST /api/reflections` | write |
| `edit_reflection` | `PATCH /api/reflections/{entry_id}` | write |
| `read_usual_meals` | `GET /api/usual-meals` | read |
| `read_usual_meal` | `GET /api/usual-meals/{usual_meal_id}` | read |
| `save_usual_meal` | `POST /api/usual-meals` | write |
| `edit_usual_meal` | `PATCH /api/usual-meals/{usual_meal_id}` | write |
| `delete_usual_meal` | `DELETE /api/usual-meals/{usual_meal_id}` | write, destructive |
| `read_seasons` | `GET /api/seasons` | read |
| `read_current_season` | `GET /api/seasons/current` | read |
| `read_season` | `GET /api/seasons/{season_id}` | read |
| `create_season` | `POST /api/seasons` | write |
| `edit_season` | `PATCH /api/seasons/{season_id}` | write |
| `make_season_current` | `POST /api/seasons/{season_id}/make-current` | write |
| `add_goal` | `POST /api/goals` | write |
| `edit_goal` | `PATCH /api/goals/{goal_id}` | write |
| `remove_goal` | `DELETE /api/goals/{goal_id}` | write |
| `add_system` | `POST /api/systems` | write |
| `edit_system` | `PATCH /api/systems/{system_id}` | write |
| `remove_system` | `DELETE /api/systems/{system_id}` | write |
| `add_habit` | `POST /api/habits` | write |
| `edit_habit` | `PATCH /api/habits/{habit_id}` | write |
| `remove_habit` | `DELETE /api/habits/{habit_id}` | write |
| `set_habit_target` | `PUT /api/habits/{habit_id}/targets/{effective_from}` | write |
| `answer_check_in` | `PUT /api/habits/{habit_id}/check-ins/{day}` | write |
| `clear_check_in` | `DELETE /api/habits/{habit_id}/check-ins/{day}` | write |
| `read_progress` | `GET /api/progress` | read |
| `read_weekly_review` | `GET /api/weekly-review` | read |
| `read_series` | `GET /api/series` | read |
| `show_chart` | `GET /api/series` | read |
| `read_instructions` | `GET /api/agent/instructions` | read |
| `list_skills` | `GET /api/agent/skills` | read |
| `load_skill` | `GET /api/agent/skills/{skill_id}` | read |
| `edit_instructions` | `PUT /api/agent/instructions` | write |
| `create_skill` | `POST /api/agent/skills` | write |
| `edit_skill` | `PATCH /api/agent/skills/{skill_id}` | write |
| `delete_skill` | `DELETE /api/agent/skills/{skill_id}` | write, destructive |
| `read_goal_status` | `GET /api/goal-status` | read |
| `read_goal_values` | `GET /api/goals/{goal_id}/values` | read |
| `record_goal_value` | `POST /api/goal-values` | write |
| `edit_goal_value` | `PATCH /api/goal-values/{value_id}` | write |
| `delete_goal_value` | `DELETE /api/goal-values/{value_id}` | write, destructive |
| `list_exercises` | `GET /api/exercises` | read |
| `add_exercise` | `POST /api/exercises` | write |
| `edit_exercise` | `PATCH /api/exercises/{exercise_id}` | write |
| `set_form_cues` | `PUT /api/exercises/{exercise_id}/form-cues` | write |
| `set_exercise_note` | `PUT /api/training-sessions/{entry_id}/exercise-notes/{exercise_id}` | write |
| `read_exercise_records` | `GET /api/exercises/{exercise_id}/records` | read |
| `list_training_sessions` | `GET /api/training-sessions` | read |
| `read_training_session` | `GET /api/training-sessions/{entry_id}` | read |
| `record_training_session` | `POST /api/training-sessions` | write |
| `edit_training_session` | `PATCH /api/training-sessions/{entry_id}` | write |
| `list_templates` | `GET /api/templates` | read |
| `read_template` | `GET /api/templates/{template_id}` | read |
| `create_template` | `POST /api/templates` | write |
| `edit_template` | `PATCH /api/templates/{template_id}` | write |
| `remove_template` | `DELETE /api/templates/{template_id}` | write, destructive |
| `list_plan_items` | `GET /api/plan-items` | read |
| `read_plan_item` | `GET /api/plan-items/{plan_item_id}` | read |
| `plan_workout` | `POST /api/planned-workouts` | write |
| `revise_planned_workout` | `PATCH /api/planned-workouts/{plan_item_id}` | write |
| `plan_rest` | `POST /api/planned-rest` | write |
| `remove_plan_item` | `DELETE /api/plan-items/{plan_item_id}` | write, destructive |
| `record_session_from_plan` | `POST /api/planned-workouts/{plan_item_id}/record` | write |
| `start_workout` | `POST /api/planned-workouts/{plan_item_id}/start` | write |
| `start_unplanned_workout` | `POST /api/training-sessions/start` | write |
| `read_workout_in_progress` | `GET /api/training-sessions/in-progress` | read |
| `record_set` | `PUT /api/training-sessions/{entry_id}/sets/{set_id}` | write |
| `remove_set` | `DELETE /api/training-sessions/{entry_id}/sets/{set_id}` | write, destructive |
| `finish_workout` | `POST /api/training-sessions/{entry_id}/finish` | write |
| `record_outcome` | `PUT /api/plan-items/{plan_item_id}/outcome` | write |
| `clear_outcome` | `DELETE /api/plan-items/{plan_item_id}/outcome` | write, destructive |
| `read_off_days` | `GET /api/off-days` | read |
| `preview_off_day` | `GET /api/off-days/{on_date}/preview` | read |
| `set_off_day` | `PUT /api/off-days/{on_date}` | write, destructive |
| `clear_off_day` | `DELETE /api/off-days/{on_date}` | write, destructive |
| `read_weekly_off_days` | `GET /api/off-days/weekly` | read |
| `preview_weekly_off_days` | `GET /api/off-days/weekly/preview` | read |
| `set_weekly_off_days` | `PUT /api/off-days/weekly` | write, destructive |
| `read_programs` | `GET /api/programs` | read |
| `read_program` | `GET /api/programs/{program_id}` | read |
| `create_program` | `POST /api/programs` | write |
| `edit_program` | `PATCH /api/programs/{program_id}` | write |
| `remove_program` | `DELETE /api/programs/{program_id}` | write, destructive |
| `preview_program_start` | `GET /api/programs/{program_id}/start-preview` | read |
| `start_program` | `POST /api/program-runs` | write |
| `preview_later_weeks` | `GET /api/planned-workouts/{plan_item_id}/later-weeks` | read |
| `edit_later_weeks` | `PUT /api/planned-workouts/{plan_item_id}/later-weeks` | write |
| `read_progression_rules` | `GET /api/progression-rules` | read |
| `set_progression_rule` | `PUT /api/progression-rules` | write |
| `remove_progression_rule` | `DELETE /api/progression-rules/{rule_id}` | write, destructive |
| `read_rules_for_session` | `GET /api/training-sessions/{entry_id}/progression-rules` | read |
| `read_training_maxes` | `GET /api/exercises/{exercise_id}/training-maxes` | read |
| `set_training_max` | `PUT /api/exercises/{exercise_id}/training-maxes/{effective_from}` | write |
| `clear_training_max` | `DELETE /api/exercises/{exercise_id}/training-maxes/{effective_from}` | write, destructive |
| `read_offers` | `GET /api/offers` | read |
| `read_offer` | `GET /api/offers/{offer_id}` | read |
| `offer_changes` | `POST /api/offers` | write |

`show_chart` (T86) is `read_series` shown: in Koach's own chat it draws a
chart card under the reply. Over MCP it returns the same series, for your
agent to draw, and Koach shows the card in your agent's conversation.

## After deploy (owner)

Connect Claude Code with the line above, call `read_profile`, record a
synthetic step count, and check it in Koach's conversation with the key's
name. Record the steps here.
