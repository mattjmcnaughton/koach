# Design direction

Status: settled against the clickable prototype, 2026-11-28. The prototype
(`prototype/`, built into `docs/product/koach-prototype.html`) is the reference
for everything here. The constitution and the PRD win wherever they differ.

## Feel

**Warm, minimal, and calm.** Koach reads like a well-kept training notebook: paper
ground, ink text, one forest-green accent, and a serif for the things the person
named themselves. It should feel like an encouraging coach, not a dashboard
judging you. The references are Things and Apple Fitness+ for calm surfaces and
one obvious next action, and accanto (the owner's other app) for the level of
craft: one set of tokens, a small set of components used everywhere, and every
state designed rather than left over.

**Phone first, workable on the web.** The main moment is opening Koach right after
training, often with one hand, and recording what happened in a few taps, so the
iPhone Home Screen app is the primary layout and is designed first. A desktop or
wide browser gets a layout of its own, modelled on accanto's: a sidebar beside the
content instead of a phone stretched across the screen. See Layout.

**Where the boldness goes.** One place: the serif. Screen titles, the names of
seasons, goals and planned workouts, and the identity line (in italic) are set in
it. Everything else stays quiet so those read as the person's own words.

## What the design must make obvious

- **Planned vs. actual.** Intended work and recorded work look clearly different,
  so a target is never mistaken for something that was done. A plan item without
  an outcome carries a dashed "Not recorded" or "Planned" pill; an outcome is a
  filled pill.
- **Rest vs. nothing planned.** Planned rest is a positive, visible state (a sky
  card); an open day reads as open (a pine card); an off day and a pause are set
  aside (stone cards).
- **Not recorded.** Missing outcomes and measurements read as unknown, never as
  zero or failure: "—", a dashed ring, a small dot.
- **Gentle about misses.** Skipping or changing plans is normal life. Nothing a
  person did or didn't do is ever red, and nothing counts a duration. A habit
  shows its **streak**: consecutive reached days or weeks, skipping planned off
  days and pauses. A break just shows the new count, never in red and never with
  an alert (T87; Matt, 2 Dec 2026: "I do like the idea of streaks as long as we respect planned off days.").
- **Result, process, repetition.** On Season a goal states a result and how it
  stands, its systems say how it is pursued, and each habit shows what was done.
- **Offered vs. changed.** What an agent offers is not yet so. An open offer has a
  plum edge, says what it would change in plain lines, and waits for the person's
  yes in the conversation; nothing on Today, Week or Season shows it as if it had
  happened.

## Tokens

All tokens live in `prototype/style.css` under `@theme`. Contrast figures are
against the ground and a card, in that order.

### Colour

| Token | Value | Role | Contrast |
| --- | --- | --- | --- |
| `cream` | `#f4f3ee` | The ground; insets inside a card | |
| `cream-deep` | `#e9e7de` | Ring and bar tracks; hover on an inset | |
| `card` | `#fefdfb` | Cards, sheets, the dock, inputs | |
| `ink` | `#1b2320` | Text; in-progress numbers | 14.5, 15.8 |
| `muted` | `#4f5953` | Secondary text | 6.5, 7.2 |
| `faint` | `#626b65` | Not-recorded values, placeholders, times | 5.0, 5.4 |
| `line` | `#e3e1d8` | Dividers inside a card | |
| `line-strong` | `#c4c5ba` | The edge of a secondary button | |
| `edge` | `#868b83` | The edge of anything typed into or toggled; the not-recorded and off marks | 3.1, 3.4 |
| `pine` | `#2d5a48` | The one accent: primary action, reached, the current tab | 7.1, 7.7 |
| `pine-strong` | `#1f4537` | Pine as text | 9.6, 10.5 |
| `pine-soft` | `#e0ebe5` | Pine tint: icon badges, open day, today in the week | |
| `honey` / `honey-soft` | `#7a5208` / `#f6eedb` | Over a limit, partly done, slipped, warm-up sets | 6.2, 6.8 |
| `plum` / `plum-soft` | `#5a4a7e` / `#ece9f4` | The agent: its mark, an open offer's edge and count, Today's offer line, clarifying questions, an agent mode that narrows what agents write, replaced | 7.0, 7.6 |
| `sky` / `sky-soft` | `#2b5578` / `#e3ebf2` | Planned rest; a device as source | 7.7 on a card |
| `stone-soft` | `#ecebe5` | Skipped, off day, paused | muted on it: 6.1 |
| `danger` / `danger-soft` | `#a8261b` / `#fbeceb` | Something Koach failed to do or refused (a request, a save, applying an offer), an invalid field, and removing or deleting | 7.0 on a card |

Rules:

- **One accent.** Pine is the only colour that means "act" or "good". The other
  hues each mean one thing and appear only as a tint with their own text colour.
- **Red is not for the person.** `danger` marks a request or save that failed, an
  offer or confirmed change that was refused, a field that can't be saved, and
  destructive actions. A miss, a skip, a "No", a slipped week and a goal that
  wasn't kept use ink, stone or honey.
- **Colour is never alone.** Every coloured state also has a word, a shape or a
  symbol, and compact numbers carry their full sentence for screen readers.
- **Light only for now.** Dark mode waits until the light theme has had real use.
  Every colour is a token, so it is a second set of values, not a redesign.

### Type

Two families, both embedded in the prototype (SIL Open Font License):

- **Koach Serif** is Newsreader (weights 500 to 700, plus a 400 italic). It sets
  screen titles, section titles, and the names of seasons, goals and plan items.
  The italic sets a goal's identity line and a quoted note. Always weight 600,
  with lining figures.
- **Koach Sans** is Source Sans 3 (weights 400 to 700). It sets everything else.
  Its figures are tabular, so numbers line up down a column, and its zero is
  plain. A typeface with a slashed zero was tried and dropped: "0 / 2" should not
  look like code.

| Step | Size / line | Used for |
| --- | --- | --- |
| `3xl` | 32 / 36 | Screen title (serif) |
| `2xl` | 26 / 32 | Season name (serif) |
| `xl` | 22 / 28 | Goal, plan item and sheet titles (serif) |
| `lg` | 19 / 24 | Section title in a card (serif) |
| `base` | 16 / 24 | Anything typed into, so iOS never zooms; the Done button |
| `sm` | 15 / 22 | Body: rows, buttons, sentences |
| `xs` | 13 / 18 | Secondary lines, hints, pills in a row |
| `2xs` | 12 / 16 | The floor: pill text, ring labels, tab labels |

Weights are 400 for reading, 600 for names, numbers and buttons. Nothing is set
in capitals, and labels are sentence case.

### Space, radius and elevation

- **Rhythm.** A 4-point grid. 16 between cards and inside a card; 8 between
  related controls; 12 inside an inset. On a phone a screen is one column, at
  most 512 wide; Layout says how it widens.
- **Radius.** 20 for a card and a sheet, 14 for a control and an inset, 12 for an
  input and an answer button, full for pills and chips. Nested corners step down.
- **Elevation.** Cards sit on the ground with a hairline and almost no shadow.
  Only the sheet, the toast and the Tell Koach field float.
- **Tap targets.** Every control answers a tap of at least 44 by 44 points
  (NFR-4). Controls drawn smaller, such as a 36-point answer button or chip,
  extend their hit area to 44 (`tap-44`).
- **Motion.** A sheet rises over 180 ms; a ring or bar fills over 500 ms; a
  button presses in slightly. Nothing moves on its own, and reduced-motion turns
  all of it off.

## Layout

Two layouts, one app: the same routes, components and content order at every
width. The wide layout only rearranges; nothing exists on one and not the other.
The shell (`fe/routes/__root.tsx` and `fe/components/TabBar.tsx`) owns the switch,
so screens never build their own navigation.

- **Phone, below 768 wide (`md`).** The primary layout. One column, at most 512
  wide, with five tabs fixed to the bottom edge: Today, Week, Koach in the centre,
  Season and You. Koach opens over the whole screen, tabs included. Content clears
  the notch and the tabs clear the home indicator (PLAT-8).
- **Wide, from 768 (`md`).** As in accanto, a sidebar 224 wide holds the logo
  and the same four tabs as rows, with the current tab in a pine tint. It stays
  in place while the content scrolls. The screen's column sits beside it,
  centred in the rest of the window and at most 768 wide, so lines stay
  readable on a large monitor. There is no bottom tab bar, and no Koach tab: the
  Tell Koach field opens Koach. An iPhone in
  landscape is wide enough for this layout, so the sidebar clears a notch at its
  left edge.
- **Koach on wide screens.** The Tell Koach field sits at the foot of the screen's
  column, so it stays next to what it records into. From 1100 Koach is a panel
  beside the screen, as in accanto, resized from its left edge; from 768 it can
  fill the window, with Chats beside the conversation at a reading width. The
  field hides while Koach is open, so only one composer shows. The panel's width
  and full screen are remembered on the device.
- **Asides, from 1024 (`lg`).** A screen may add a second column for context,
  about 256 wide, as accanto's month view does. An aside only repeats or
  summarises: everything in it is reachable in the single column on a phone.
- **Sheets** are bottom sheets on a phone and centred dialogs from `md` up.
- **Hover** styles apply only where the pointer can hover, so a tap on an iPhone
  never leaves a control looking hovered. Every control keeps a 44-point target
  at every width.
- **Proof.** Each screen ticket shows its states at 390 × 844 and at 1440 × 900,
  and its Playwright checks run at both sizes.

## Components

One of each, in `prototype/src/ui.tsx`:

- **Card.** The one surface. Tones are states: plain, sky (planned rest), stone
  (off day, paused), pine (an open day, an empty screen).
- **Section title.** Serif, with an optional action at the far end.
- **Button.** Primary (pine, one per card or sheet), secondary (outlined),
  ghost (pine text, for adding and quiet actions), danger (red text).
- **Icon button.** 44 points, always with a spoken label.
- **Answer button.** The quiet Yes and No of a check-in. An outline until
  pressed; "No" fills ink. Goals have none: a goal's status is always worked out.
- **Pill.** Outcomes read back in full (done, partly done, skipped, replaced);
  dashed for not recorded and planned; plum for the built-in agent and sky for a
  device as source.
- **Compact number.** "4,100 / 8,000", "≈650+ / ~2,200 kcal", "1 / ≤1 portion",
  "Off", "—". Colour carries the state (UI-4) and the sentence is there for
  screen readers.
- **Ring.** Up to four on Today. A dashed, empty ring when nothing is recorded.
- **Recent record.** One quiet mark per period for the last 7 days or 4 weeks
  (SEA-11): a filled dot for reached, a hollow ring for recorded but not reached,
  a small dot for not recorded, a dash for off. Shape carries the meaning, so
  colour never has to, and there is no count beside it. A key sits once at the
  foot of Season.
- **Weekly marks.** A keep goal's weeks, in the same shapes: a filled dot for a
  week held, a hollow ring for a week slipped, a small dot for a week not
  recorded. Up to the last 8, oldest first, with "Last 7 weeks" beside them, or
  "Its last 6 weeks" once the window is over. Never a count of weeks held.
- **Sheet.** A bottom sheet on a phone, a centred dialog on wider screens. Title
  in the serif, one primary action at the bottom right, a destructive action at
  the bottom left. The conversation's title carries the agent mode as a pill.
- **Offer card.** An agent's offer, in the conversation under the reply that
  explains it. See Offers.
- **Confirmation sheet.** The person's own change that touches several things:
  every line listed, a count, Cancel and Confirm. See Offers.
- **Field.** Label above, 16-point input with a 3:1 edge, an optional one-line
  hint below. Hints appear only where the person commits to something (UI-11).
- **Tabs.** Today, Week, Koach, Season and You on every phone screen. The current
  tab has a pine tint behind its icon; Koach is plum, with a dot while it answers.
  On wide screens the screens move to the sidebar and Koach to the Tell Koach
  field (see Layout). Today's quick-add chips sit under its header.
- **Composer.** A box two lines tall that grows with what is typed, with photos,
  dictation and Send in a row beneath it.
- **Failure note.** See States.

## States

| State | How it shows |
| --- | --- |
| Not recorded | "—" in faint; a dashed ring; a small dot in a recent record; a dashed "Not recorded" pill. Never 0 |
| In progress | The number in ink |
| Reached, on target, within a limit | The number in pine; a filled dot |
| Over a limit | The number in honey. Never red |
| Estimated | "≈" before the value, until the person sets it |
| Incomplete | A trailing "+", such as "650+": the known sum with a gap |
| Off day, paused | "Off" or "Paused" in faint; a dash in a recent record; a stone card or pill |
| Planned rest | A sky card with its own Done and Something else |
| Open day | A pine card that invites planning, rest or an off day |
| Empty | One sentence in muted, or a pine card with what to do next |
| Skipped, replaced, partly done | Stone, plum and honey pills, read back in full |
| Offer, open | A card with a plum edge: its line or lines in ink, the count in plum, "Nothing changes until you apply." and a pine Yes or Apply beside Not now |
| Offer, applied | The card recedes to an inset: a check and "Applied Nov 28" in pine |
| Offer, not now | The same inset with "Not now" in muted. Nothing else marks it |
| Offer, refused | The inset with a red note naming the line that was refused and why, and "Ask again for a fresh offer." Nothing was applied |
| Agent mode | A pill beside the conversation's title: stone for Apply directly, plum for Ask first and Read only |
| Goal status | Grey for not known or nothing recorded, ink for not yet, pine for reached, holding or kept, honey for slipped or not kept (UI-4) |
| Failure | A red note beside the action that failed: what happened, in one sentence, and the same action again ("That didn't reach Koach. What you typed is still here." with Send again). Nothing typed is cleared (NFR-3) |
| Invalid field | A red line above the sheet's actions, saying what to enter |

## Season: goals, systems and habits

- **Goal card.** A small line with the kind and end date ("Reach goal · by Jan
  31", "Keep goal · until Mar 31", or the kind alone), the result in the serif,
  the identity line in italic, then the status in the compact-number style: "Not
  yet · best 205 lb" (ink), "Reached Nov 7" (pine), "Holding · 172.4 lb on Nov 28"
  (pine), "Slipped · 61 bpm on Nov 28" (honey), "Kept · 5 of 6 weeks recorded"
  (pine), "Not kept · 3 of 4 weeks recorded" (honey), "Not known" (faint). A status
  shows the date of its evidence and never how long.
- **Nothing to press.** A goal's status is worked out from one number, so the
  card has no status buttons. A goal that reads goal values has "Add value"
  beside its status; a goal that reads a personal record or body weight has
  nothing there, because the log supplies its number.
- **Add value.** A short sheet: the goal and what it reads, a date, the number in
  the goal's unit, and the values recorded so far beneath. Tapping one edits or
  deletes it. A date holds one value, and the sheet says when saving replaces one.
- **Weekly marks.** Under a keep goal's status (see Components).
- **Peers (T75).** Goals and systems are peers: a Goals section, then a Systems
  section, each system once however many goals it serves. A goal card adds the
  gap left ("20 lb to go"), **Served by** with its systems as chips, and **This
  week** with the sessions that served it, ◎ on the ones it was the focus of.
- **System.** A card of its own: its title in the serif, its when-and-where
  line, its progression rule if it has one, **Serves** with its goals as chips,
  then its habits. Tap the heading to edit it.
- **Links in place.** Change on Served by or Serves turns the chips into
  toggles that save on the tap; the server confirms, and a refusal or failure
  is named beside them with Try again. A goal's last system and a system's last
  goal can't be unlinked, and the card says so without asking the server.
- **Habit.** A row inside its home system: title and cue on the left, compact
  number and recent record on the right. Tap to edit. A system with no habits
  offers common ones (Lift 3× a week, Run 3× a week, 8,000 steps, 7 h sleep)
  to add in one tap; Add habit's sheet starts from the same ones.
- **Adding.** "Add goal" asks, in one sheet, for the kind (Achievement or
  State), the result, what it reads (values I record, with a unit; body weight;
  or, for an achievement, a personal record or a best time over a distance), the
  direction and number, an optional end date ("Reach it by" or "Keep it until"),
  an identity, and the systems serving it: existing ones as chips, a new one, or
  both. A personal record or best time names itself when the result is left
  blank. Kind, reading, threshold and end date are fixed afterwards and shown
  read-only when editing; the sheet says to remove the goal and add another to
  change them.

## Offers, the agent mode and confirmations

- **Offers live in the conversation.** An offer sits under the agent's reply
  that explains it, whichever agent made it. The reply gives the reason; the card
  gives only what would change. There are no "Why?" links, no previews in Week,
  no suggestions list and no change history.
- **One write.** A card with the change as one sentence in the person's terms
  ("Eat to my calorie target: about 2,150 kcal a day from today, instead of
  2,200"), then Yes and Not now.
- **Several writes.** A summary card: a title, one plain line per write, what it
  touches in plum ("6 workouts", "2 workouts · 5 off days"), "Nothing changes
  until you apply.", then Apply and Not now. Up to 8 lines show; more sit behind
  "Show all".
- **Settled.** Once applied, declined or refused, the card recedes to an inset
  and reads back its state (see States). A settled summary keeps its lines behind
  "Show all". An offer applies whole or not at all, and at most once.
- **A suggestion** is an offer nobody asked for. It starts its own turn, names the
  progression rule or the readings it followed, and looks like any other offer.
- **Today.** While any offer is open, one plum line, "Koach has an offer", sits
  between the plan items and the habits and opens the conversation at the newest
  open offer, with that turn ringed. It shows no count (default (recommendation), awaiting Matt; TDD R2 Q15). From R3 it names the
  agent of the newest open offer, such as "Claude has an offer" (default
  (recommendation), awaiting Matt; TDD R3 Q4).
- **An external agent's offer** looks like the built-in agent's, under that
  agent's message in plain text with its name where Koach's would be. Revoking
  the agent closes its open offers to an inset, "Closed: <name> was
  disconnected" (default (recommendation), awaiting Matt; TDD R3 Q10).
- **Connecting an app (R3).** The consent page at `/connect/{id}` sits outside
  the tabs, as sign-in does: one column at most 480 wide at every width, no
  sidebar, and the first screen on the redesign's Figtree and dark mode. "<name>
  wants to connect to your Koach" in the serif; ruled rows for who published it,
  where Koach sends you back and the account it reaches; a honey note for apps
  that run on a computer; "What <name> can do" under the external agents' mode,
  as rows marked Can, Only as a suggestion and Can't; the name field; and Deny
  beside a pine Approve, which arms only once the page has been focused a moment. You › External agents lists connections and keys together, each
  with Disconnect or Revoke behind a one-line confirmation (TDD R3 9).
- **The daily review (R4).** Each of its suggestions is a turn of its own,
  labelled "Daily review · Mon 30 Nov" where the agent's name would be, over its
  card. You › Daily review holds the switch, the time, the most suggestions and
  the monthly budget, the month's spend in ink ("Spent $2.14 of $10.00 in
  December"), turning honey once used up ("The daily review stops until 1
  January.", never red), and one line about the last review (default
  (recommendation), awaiting Matt; TDD R4 Q15).
- **Home city (R4).** A row in You › Profile opening a sheet with a search field
  and up to 5 places, and the line "Koach sends only this city to Open-Meteo, for
  forecasts." A forecast the agent read is a quiet "Looked at the forecast for
  <city>" line whose detail carries "Weather data by Open-Meteo.com" (TDD R4 9).
- **The forecast on screen (T78).** Matt chose weather on screen with the core
  refactor plan (decision 2), which overtakes TDD R4 Q12's "no weather on
  Today". Today's header carries one line under the date, a sky icon with the
  high and low and the first wet hour from now ("50° / 36° · Rain from 4 pm"),
  with "Weather data by Open-Meteo.com" linked beneath it. A planned run's
  card, until it's recorded, shows the forecast at its planned hour ("At 5 pm:
  46° · 80% rain · Light rain"), or the day's when it has no time; sky-soft
  when rain is 50% or likelier, cream otherwise. Each Week day the forecast
  holds shows a small icon with its high and low before its "+", with the
  Open-Meteo credit under the days; past days and days beyond the forecast show
  nothing. With one of the high and low left out, the other is named ("High
  13°"). Without a home city, Today's line is
  the link "Set your home city for the forecast" and nothing else shows. With
  the provider down and nothing cached, Today says "Forecast not available
  right now." with Try again, and run cards and Week show nothing. A value the
  forecast left out is never filled in.
- **Agent mode.** Three radio rows in You, each with one line saying what it
  means, and "Applies to Koach and to external agents. No agent can change it."
  The conversation shows the mode as a pill beside its title. In Ask first, what
  the person asked to record arrives as an offer card. In Read only, the agent
  says the mode is Read only and records and offers nothing.
- **Confirmation sheet.** The person's own multi-item changes (starting a
  program, "This and later weeks", an off day over unrecorded plans, starting a
  pause, and what unpausing puts back) are not offers. They open a sheet titled
  with the change, one line of what it means, every line listed, a count, and
  Cancel and Confirm. Unpausing lists what it would put back with a tick beside
  each line, so the person can leave some out. If a line is refused, a red note
  names it and nothing changes.

## Decisions made in the prototype

- **Forest green holds.** It stays the single accent, on a warm paper ground.
- **Serif for names, sans for everything else.** Embedded fonts replace the
  system stack, so Koach looks the same on every device. Their weights were
  checked on the owner's iPhone in the Home Screen app on 2026-11-28 and hold.
- **Numerals** are lining and tabular, with a plain zero.
- **Today's density.** The workout card leads with one full-width Done; Partly,
  Skipped and Something else sit beneath as quieter buttons. A planned workout
  stays a one-line summary until tapped (UI-3).
- **Recording.** One tap for Done, with "Add details" offered in the toast; the
  other outcomes open the sheet with that outcome chosen.
- **Week** is one card of seven day rows with a single "+" each, not seven cards.
  It shows only what is planned and recorded, never what an offer would change.
- **Offer cards say only what changes.** The agent's words carry the reason, so
  the card has no rationale, no icon and no per-line "why".
- **One shape for marks.** A keep goal's weeks reuse the habit record's dots, so
  Season has one key, and a slipped week is a hollow ring rather than a colour.
- **The agent mode is a pill, not a banner.** It is always visible in the
  conversation and turns plum only when it narrows what agents write.
- **Dark mode** waits (see Colour).
- **Motion** stays minimal (see Motion).

## Still open

- Whether a goal's status belongs on Today as well as Season.
- Units: the prototype shows lb and miles throughout, while the TDD's examples
  are in kg. Goal thresholds are shown in the unit the log shows, and goal values
  in the unit the person named.
- A long confirmation, such as a pause that removes 18 plan items, lists every
  line. Whether to group them by program is undecided.
