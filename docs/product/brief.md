# Product brief

Status: draft, updated 2026-10-24. Direction, not requirements. Domain meanings
live in [CONTEXT.md](../../CONTEXT.md); MVP scope and requirements live in the
[PRD](prd.md). "The first version" here means the MVP, which the PRD builds in
several releases.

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
a suggestion. In the first version it records entries from a sentence or a meal
photo, drafts program and target changes as proposals, suggests progressions and
plan changes on its own, and explains the numbers behind them. Everything it does
can also be done, or corrected, by hand.

## Depth we are aiming for

Comprehensive must not mean shallow. Over time, each area should stand up to the
best single-purpose app, with an AI agent making it faster and smarter:

- **Lifting** on par with Strong or Hevy: a reusable exercise library, structured
  programs, set-by-set logging, personal records, and progression. The agent
  suggests the next planned workout's loads by following the person's own progression
  rules, and adapts to how recovery is going.
- **Endurance** on par with Strava: rides, runs and rucks with distance, pace,
  heart rate, routes and splits. The agent explains trends and adjusts the plan.
  Training sessions are entered by hand or through the agent at first; imports from
  Strava, watches and phones come later, so the model must leave room for them.
- **Food** on par with MyFitnessPal, AI-driven from the start: describe or
  photograph a meal and the agent breaks it into portions with estimated
  nutrition and food labels (vegetable, whole grain, and so on), asking a
  clarifying question when it matters. It remembers usual meals so recurring food
  is recognized consistently. Everything it fills in can be edited, and any meal
  can be entered by hand. A food database or barcode lookup may come later.

The first version reaches this depth in lifting structure and food; endurance and
devices come later, and the model leaves room for them.

## Who it is for

A few people, each using Koach privately for their own health and training. Only
people on a sign-up allowlist can join, and nobody sees anyone else's data. Shared
coaching, admins and social features are out of scope.

## Core experience

- **Season, goals, and practices.** A current season with a few goals. Each goal
  has zero or more practices, such as "2 L of water a day", "ride 3 times a week",
  or "see a friend twice a week", measured by a check-in, a count, or an amount.
  Each practice target reads as at least, at most, or about, so limits and calorie
  targets read honestly.
- **One log.** Everything that actually happened is recorded once as an entry:
  training sessions, meals, drinks, measurements (steps, weight, sleep),
  reflections on how you felt, and moments such as coffee with a friend. One entry
  can count toward several practices.
- **Plans for anything.** Plan items on dates, such as a workout, a meal prep, or
  dinner with a friend, each with an honest outcome: done, partly done, skipped,
  or replaced. Planned rest is a real choice. An off day sets a date aside from
  the season entirely: nothing is planned or judged, and Koach leaves it alone.
- **Training structure.** An exercise library with personal records, workout
  templates with per-set targets, and programs that lay templates out by week.
  Changes that span a program, and anything the agent originates, arrive as a
  proposal: previewed, applied only when the person applies it, and listed in a
  change history.
- **Profile and calorie math.** Steady facts plus weight measurements let Koach
  suggest a calorie target with the calculation shown; targets change only when the
  person adopts them.

## The experience on a phone

Koach opens to **Today**, and Today puts the plan first: the date and season week,
a few rings for the day's main practices, then today's plan items, each answerable
in one tap. Rest and open days read as positive states, not gaps. Below sit any
waiting suggestions, gathered into one line, then the day's practices and today's
log.

Four tabs hold everything: **Today**, **Week** (the week's plan and practices,
with the log continuing back as "Earlier"), **Season** (goals and practices), and
**You** (profile, body weight, usual meals). A **Tell Koach** bar sits above the
tabs on every screen: type, dictate, or attach a photo, and the conversation opens
over whatever you were doing. Quick-add chips above it follow the day: today's
steps at any time, the usual breakfast and a weigh-in in the morning, a reflection
in the evening.

Screens are **summary first, details on tap**. A planned workout is one line until
you open it; progress is a compact number such as "4,100 / 8,000", with colour
carrying the state and red never used. Missing values read as not recorded, never as zero.

The **conversation** shows its working quietly: what the agent looked at, what it
recorded (each with Edit and Delete), and what it proposed. Every suggestion links
back to the point where the agent explains it.

Explanation stays out of the way. Koach says one short line only where the person
commits to something, such as "Nothing changes until you apply".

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

The PRD treats these as acceptance constraints. The
[constitution](../constitution.md) states what they mean for the system.

## Platforms

In the first version: a responsive web app the person can add to the phone's Home Screen
as the Home Screen app, an API, and an MCP server (built with FastMCP). The MCP
server lets an external AI agent, such as Claude or ChatGPT, help the person set up
seasons, practices and programs, pull their data out, or record for them. The web
app, Koach's own agent, and connected agents all go through the same capabilities,
so anything one can do, the others can too, and everything an agent records shows
which agent recorded it. A dedicated iOS app follows later.

## Design direction

Warm, minimal, phone-first. See [design direction](design.md).

## Later, not now

**Prompts and inspiration.** Two separate ideas: Koach *asks* (how you slept,
"how did that feel?" after training, a weekly look back, with answers becoming
reflections; unanswered ones lapse without nagging) and Koach *offers*
(inspiration: quotes and passages the person saved, surfaced back to them). The
first version has only quick-add chips, including the morning weigh-in.
Notifications come first after it: an opt-in weigh-in reminder, an evening
reflection reminder, and word that suggestions are ready. The rest come later.

Also later: a dedicated speak button, device data (a measurement endpoint for
phone steps and sleep, then Strava and wearables), endurance depth, trends and
dashboards, detailed nutrition databases, stored meal photos, offline recording,
and data export beyond what a connected agent can read. The domain is designed to
accommodate these; each needs its own decision before it is built.

## How we are building it

1. **Prototype ↔ domain design, cycled.** A browser-local clickable prototype with
   synthetic data, built alongside `CONTEXT.md`, until the interactions and
   language were settled. Done; what it settled is recorded in the PRD.
2. **PRD and constitution, in parallel.** The [constitution](../constitution.md)
   (agreed 2026-10-19) sets the product and engineering principles; the PRD sets MVP
   scope and requirements within them.
3. **TDD** for the MVP.
4. **Tickets**, delivered in waves; the prototype is then retired as a reference.

Fly.io is the intended hosting environment.
