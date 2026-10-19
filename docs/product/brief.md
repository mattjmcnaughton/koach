# Product brief

Status: draft, 2026-10-17. Direction for the prototype phase; not a requirements
document. Domain meanings will live in `CONTEXT.md` once agreed, and MVP scope in a
PRD after the prototype is accepted.

## What Koach is

Koach is a comprehensive companion for a **health season**: a phase of life
organized around a few chosen health goals. Being comprehensive is the core idea.
Training, food, water, movement, sleep, how you feel, and time with people all
live in one place, because they affect each other and a person lives them as one
life, not as separate apps.

**Choose what this season is about → decide how to practise it → plan the days →
record what actually happened → reflect, look back, and adjust.**

The plan is a helpful default, not a contract. Real life (soreness, travel, a
bad night, a better offer to ride with friends) decides what happens, and Koach
records that honestly instead of pretending the plan was followed.

Koach is designed from the start to be operated by an AI agent as well as by
hand. The agent records what the person asks it to and proposes anything else as
a suggestion. It is part of the first version for food logging and for drafting
program changes as proposals; everything it does can also be done, or corrected,
by hand.

## Depth we are aiming for

Comprehensive must not mean shallow. Over time, each area should stand up to the
best single-purpose app, with an AI agent making it faster and smarter:

- **Lifting** on par with Strong or Hevy: a reusable exercise library, structured
  programs, set-by-set logging, personal records, and progression. AI suggests the
  next session's weights and adapts to how recovery is going.
- **Endurance** on par with Strava: rides, runs and rucks with distance, pace,
  heart rate, routes and splits. AI explains trends and adjusts the plan. Sessions
  are entered by hand or through the agent at first; imports from Strava, watches
  and phones come later, so the model must leave room for them.
- **Food** on par with MyFitnessPal, AI-driven from the start: describe or
  photograph a meal and the agent breaks it into portions with estimated
  nutrition and food labels (vegetable, whole grain, and so on), asking a
  clarifying question when it matters. It remembers usual meals so recurring food
  is recognized consistently. Everything it fills in can be edited, and any meal
  can be entered by hand. A food database or barcode lookup may come later.

The prototype explores the shape of the domain, not this depth; the model must
leave room for it.

## Who it is for

One person, its owner, using a private app for their own health and training.
Shared coaching, multiple users, and social features are out of scope.

## Core experience

The shared language is in [CONTEXT.md](../../CONTEXT.md).

- **Season, goals, and practices.** A current season with a few goals. Each goal
  has zero or more practices, such as "2 L of water a day", "ride 3 times a week",
  or "see a friend twice a week", measured by a check-in, a count, or an amount.
- **One log.** Everything that actually happened is recorded once as an entry:
  training sessions, meals, drinks, measurements (steps, weight, sleep),
  reflections on how you felt, and moments such as coffee with a friend. One entry
  can count toward several practices.
- **Plans for anything.** Plan items on dates, such as a workout, a meal prep, or
  dinner with a friend, each with an honest outcome: done, partly done, skipped,
  or replaced. Planned rest is a real choice.
- **Training structure.** An exercise library, workout templates with per-set
  targets (rep ranges or as many as possible, absolute or percentage loads,
  warm-up and working sets, rest, supersets), and optional effort per session
  and per set.
- **Programs and proposals.** A program is a sequence of workout templates by
  week and day. Changes that span a program arrive as a proposal: previewed in
  the week, applied only when the person taps Apply, listed in a change history,
  and undoable until anything they touched has an outcome. The agent drafts
  proposals on its own (suggestions) or on request.
- **Target direction.** Each practice target is at least, at most, or about
  (with a tolerance), so limits and calorie targets read honestly.
- **Profile and calorie math.** Steady facts (height, sex, birth date, activity
  level) plus weight measurements let Koach suggest calorie targets with the
  calculation shown; targets change only when the person adopts them.
- **Today, week, and history** are views of the log and the plans.

## Principles we expect to hold

- Plans and actual events stay distinct; recording reality never rewrites the plan.
- Unknown is not zero, and an unrecorded plan is not a skipped one.
- Planned rest is a real choice, different from an empty day.
- Every entry shows where it came from; estimates stay marked as estimates.
- Nothing the agent originates takes effect without the person's agreement.
- Recording must be really easy: a tap, a sentence, or a photo, taking seconds on a
  phone. When a design choice trades recording ease against precision, ease wins
  and precision comes from the agent and later corrections.
- Personal health data stays private and server-side.

These are candidates for a future constitution, to be tested against the prototype.

## Platforms

From the start: a responsive web frontend, an API, and an MCP server (built
with FastMCP) so an external AI agent, such as Claude or ChatGPT, can drive Koach
for the person. A dedicated iOS app follows later. The web app, the iOS app,
Koach's own agent, and connected agents all go through the same capabilities, so
anything one can do, the others can too, and everything an agent records shows
its source.

## Design direction

Warm, minimal, phone-first. See [design direction](design.md).

## Later, not now

**Prompts and inspiration.** Two separate ideas: Koach *asks* (prompts for a
morning check-in, "how did that feel?" after training, a weekly look back, with
answers becoming reflections or journal notes; unanswered prompts lapse without
nagging) and Koach *offers* (inspiration: quotes and passages the person saved,
surfaced back to them). Both come after the first version.

Agent coaching beyond food logging and program proposals (progression advice,
personal records), trends and dashboards, device integrations (phone steps,
Strava, wearables), detailed nutrition databases, and data export. The domain is designed to accommodate these; each needs its
own decision before it is built.

## How we are building it

1. **Prototype ↔ domain design, cycled.** A browser-local clickable prototype with
   synthetic data, built alongside `CONTEXT.md`. Questions surfaced by the
   prototype are decided one at a time, with a worked example, then the prototype
   is brought back into line. Repeat until the interactions and language are
   locked in, ending in a written prototype review.
2. **Constitution.** Agreed product and engineering principles.
3. **PRD and TDD** for the MVP.
4. **Tickets**, delivered in waves; the prototype is then retired as a reference.

Fly.io is the intended hosting environment.
