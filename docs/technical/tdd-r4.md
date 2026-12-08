# TDD: R4 Daily review

Status: the daily review (T64, T66–T70) is archived, never built (Matt, 2026-12-08, issue #35); the weather tickets that landed stay. Earlier: ready to build as defaults, 2026-11-29. Written by the AI so R4 can
start building as R2 and R3 land. The owner is away and has authorized overnight
work through R4, so every open product question (Q1 to Q15) and every decision
(D41 to D48, ADRs 0013 and 0014) takes the AI's recommendation as a **default
(recommendation), awaiting Matt**: builders build to it, and the owner can veto
any of them. The body states each default where it applies, marked "(Qn default,
awaiting Matt)". A veto changes this document first, then the tickets it names
(constitution 7.3). The weather provider (Q1) is the one choice the PRD names as
the owner's (PRD 11, Still open 1); section 6.1 compares the options. Section 12
is the ticket list.

Builds on the [PRD](../product/prd.md) (the R4 row in section 4, AGT-16, PRIV-6,
UI-8 and `read_weather` in 6.1), [CONTEXT.md](../../CONTEXT.md), the
[constitution](../constitution.md), the [R0 and R1 TDD](tdd-r0-r1.md), the
[R2 TDD](tdd-r2.md) and the [R3 TDD](tdd-r3.md), whose rules and decisions D1 to
D40 still hold, ADRs [0001](../adrs/0001-sign-in-with-oidc-and-revocable-sign-ins.md)
to [0012](../adrs/0012-external-agents-offer-in-one-call-on-a-turn-of-its-own.md),
and the two ADRs this TDD proposes:
[0013](../adrs/0013-forecasts-from-open-meteo-for-a-city-level-home-location.md)
(the weather ADR PRIV-6 asks for) and
[0014](../adrs/0014-the-daily-review-runs-from-an-hourly-job-on-its-own-budget.md)
(the scheduled job and the budget). The daily review is R2's suggestion run
(ADR 0010) with a schedule and a budget, and it offers the way R3's external
agents do, one offer per Turn of its own (ADR 0012).

## 1. Scope

- **R4:** AGT-16 (the daily review, its schedule, its suggestion limit and its
  budget), AGT-15 (progression suggestions from the daily review), AGT-18 and
  AGT-19 (its suggestions are Turns in the conversation, and only there), PRIV-6
  and the weather tool `read_weather` (6.1), ACC-3 (home location, deferred from
  R2 by TDD R2 Q5), UI-8 (the daily review's settings and home location in You),
  PRIV-3 (the weather provider in You's processors), NFR-5 (the budget's month is
  a calendar month in the profile's time zone), constitution 3.4 (one review per
  User and day, whatever the machines do).
- **Exit criterion (PRD):** the review posts its suggestions in the conversation
  on schedule for a week within its budget, and stops when the budget is used up
  (T70, and the release gate in 10).
- **Not here:** Notifications, including "Suggestions ready" (they follow R4 and
  reuse its job, 11); pause and resume (R5); a weather card on Today (Q12 default,
  awaiting Matt); weather alerts; the device's own location (Q2 default, awaiting
  Matt); evals or a quality bar for the review's suggestions (NFR-2, PRD 11).
- **R2 and R3 that R4 builds on and that have not landed** as of this draft
  (`main` at 8f5f706): R2 T40 (offers), T42 (off days), T44 (profile), T47
  (training max) and T54 (other seasons) are on `main`. R2 T41 (offer cards),
  T48 (programs), T50 (progression rules), T51 (suggestion runs), T52 and T55
  have not landed, and nothing of R3 has. Section 12 names each R4 ticket's
  dependence on them. This design assumes they land as the R2 and R3 TDDs
  describe; where R4 needs something they do not promise, it says so (4).

## 2. Domain rules touched

Constitution 7.3. Each rule, where this document designs it, and the ticket whose
proof tests it.

| Rule | Designed in | Proved by |
|---|---|---|
| 1.1 Unknown is not zero | 7.3 (a model call with no reported cost is never counted as free), 6.4 (no forecast reads "not available", never a guess) | T64, T66 |
| 1.9 Failures are explicit | 5.5 (a failed review shows as failed and is not retried), 6.4 (the provider unreachable is a named error) | T63, T66 |
| 2.1 Nothing an agent originates takes effect until confirmed | 5.4 (the review can only offer) | T66 |
| 2.2 An offer applies whole, only by the person | 5.4 (its offers are ordinary offers) | T66, T68 |
| 3.4 Retries are safe; concurrent rules hold | 5.2 (one review per User and local date by a unique index), 7.2 (one spend row per model response) | T64, T66 |
| 4.1 Agents do what the API does, as the agent mode allows | 6.5 (`read_weather`, `search_places` and the home location through `edit_profile`), 8.1 (the review's settings are person-only) | T63, T64 |
| 4.2 Tool calls visible; offers at their Turn | 5.4 (each suggestion is a Turn with its reply and one offer) | T66, T68 |
| 4.4 One model seam; a stub in tests | 7.2 (cost is read at the seam; the stub reports one) | T64 |
| 5.4 Health data goes only to named processors | 6.2 and 6.3 (the provider gets a city's coordinates and never health data), ADR 0013 | T63, T65 |
| 6.1 Dates are local calendar dates | 5.2 (the review's date and time follow the profile's time zone), 7.3 (the month too) | T64, T66 |
| 6.2 Units are stored in metric, exactly | 6.4 (forecasts are fetched metric and shown in the person's units) | T63, T65 |
| 8.2 Telemetry carries no personal data and no conversation text | 6.3 (no coordinates or place names in logs or spans), 5.6 (the review's text stays out of Logfire) | T63, T66 |
| Terms: Daily review (new), Review budget (new), Home location (new), Suggestion run, Suggestion, Profile | 5, 6.2, 7 | T63, T64, T66 |

## 3. Architecture

Unchanged from the earlier TDDs (R1 TDD 3, R2 TDD 3 and 7, R3 TDD 3, ADRs 0003,
0008, 0010 and 0012). R4 adds:

- `services/scheduler.py`: the hourly job, an asyncio task started in the app's
  lifespan beside the MCP server, that inserts each User's due daily review as a
  waiting suggestion run (5.2, ADR 0014). It holds no state of its own:
  everything it decides is in Postgres.
- `services/daily_review.py`: what a review checks when claimed, what it reads,
  and its limit of offers (5.3 to 5.5). The R2 runner (`services/suggestion_runs.py`,
  T51) starts it like any suggestion run.
- `agents/daily_review.py`: the offer-only agent definition for the review, beside
  R2's `agents/suggestions.py`, with read tools, `read_weather` and
  `offer_changes`.
- `services/review_budget.py` and `models/model_spend.py`: what each model call of
  a review cost, as OpenRouter reports it, and what is left this month (7).
  `services/models.py` gains the wrapper that reads each response's cost (7.2);
  it stays the only module that imports the provider SDK.
- `services/weather.py`: the weather provider's adapter (`OpenMeteo`), with the
  forecast cache, place search and the location rules of ADR 0013 (6). It is the
  only module that calls the provider, as `services/openrouter.py` is for
  OpenRouter's key API.
- Frontend: home location in You › Profile, a Daily review card in You, the
  review's Turns and the forecast read in the conversation (9).

A review, end to end, for a person in America/New_York on Mon 30 Nov 2026:

1. At 05:47 local (10:47 UTC), the hourly tick finds the person's review time,
   05:30, passed, no review yet for 30 Nov, the review on, and a model key. It
   inserts a waiting run `daily_review` for (User, 2026-11-30), `on conflict do
   nothing`.
2. The runner claims it, checks it (5.3), and starts a hidden agent Turn of kind
   `suggestion`, labelled the daily review.
3. The agent reads the last 14 days of the log, the next 7 days of plans, the
   season, the progression rules that apply, and the forecast for Brooklyn.
4. It sees Wednesday's planned ride on a day of 90% rain and a dry Thursday, and
   calls `offer_changes` once: a reply, "Wednesday looks wet all day (90%
   rain); Thursday is dry", and one write moving the ride to Thursday. That
   offer gets a visible Turn of its own (5.4).
5. Each model response's cost is recorded against November's budget as it
   arrives (7.2). The review spends $0.04 and ends `done`.
6. The person opens Koach: Today reads "Koach has an offer"; the conversation
   shows "Daily review · Mon 30 Nov" over the offer; Yes moves the ride.

## 4. What R4 changes in R1's to R3's shared pieces

- **`profiles`** gains the home location's columns (6.2) and the review's
  settings (8.1). `PATCH /api/profile` sets the home location; the review's
  settings have their own person-only route (8.1).
- **`suggestion_runs`** (R2 T51) gains `kind = 'daily_review'`, `review_date`, a
  unique index for one review per User and date, and the skip reasons R4 adds
  (5.2, 5.3).
- **The runner** (R2 T51) starts a daily review like a progression run. What it
  adds is the budget: a review's model is the seam's model wrapped to record
  cost and stop at the budget (7.2).
- **`offer_changes` in a suggestion Turn.** R2 has one offer per Turn and one
  suggestion per run. A daily review may make up to 3 suggestions, each a Turn
  with its own reply and offer (AGT-18), so in a daily review `offer_changes`
  takes R3's shape, `{id, title, message, writes}`, and each call is an offer on
  a Turn of its own, built by R3's `services/offers/external.py` (ADR 0012). The
  review's own Turn holds its reads and stays hidden. This is the one place R4
  needs something R2 and R3 do not promise: T59 must expose the "offer on a Turn
  of its own" step for an agent ID other than an external agent's (5.4).
- **`services/models.py`** gains a cost-recording wrapper (7.2), and the stub
  model reports a configurable cost so the budget can be tested (constitution
  4.4).
- **The catalog** gains `read_weather` and `search_places` (6.5), and
  `edit_profile` gains `home_place`. The review's settings join `PERSON_ONLY`
  (8.1, Q4 default, awaiting Matt).
- **You's processors list** (PRIV-3) gains the weather provider, "Open-Meteo:
  your home city only, for forecasts" (6.3).
- **The lifespan** in `app.py` starts and stops the hourly job beside the MCP
  server and `shutdown_replies` (5.2).

## 5. The daily review (AGT-16, D43, D44, ADR 0010, ADR 0014)

### 5.1 Settings and their defaults

| Setting | Default (PRD) | Range | Column on `profiles` |
|---|---|---|---|
| On or off | On (Q3 default, awaiting Matt) | on, off | `review_enabled bool not null default true` |
| Time | 05:30 | 04:00 to 11:00, in 30-minute steps (Q5 default, awaiting Matt) | `review_time time not null default '05:30'` |
| Most suggestions | 3 | 1 to 3 (Q14 default, awaiting Matt) | `review_max_suggestions int not null default 3` |
| Monthly budget | $10.00 | $1 to $50, whole dollars (Q14 default, awaiting Matt) | `review_budget_usd numeric(6,2) not null default 10.00` |

Every default holds for existing profiles through the migration's server
defaults, so the review starts for everyone with a model key the morning after
T64 deploys, unless it is off (Q3 default, awaiting Matt).

### 5.2 The hourly job and the claim (D43, ADR 0014)

```sql
suggestion_runs (
  ...,                              -- R2 T51's columns
  kind text not null,               -- 'progression' | 'daily_review'
  review_date date,                 -- the local date it reviews; daily_review only
  ...
)
-- unique (user_id, review_date) where kind = 'daily_review'
--   (no deleted_at filter: a review is never deleted, so a date is reviewed once)
-- check ((kind = 'daily_review') = (review_date is not null))
```

- **The job** is one asyncio task per process, started in the lifespan. It wakes
  once an hour at a minute chosen at random when the process starts, so the Box
  and a second machine during a deploy do not tick together, and so a review
  lands between its time and about an hour after.
- **Each tick** runs one statement that inserts a waiting `daily_review` run, `on
  conflict do nothing`, for every User whose profile has the review on, whose
  local time (`now() at time zone profiles.time_zone`) is at or after
  `review_time` and before 12:00 (Q5 default, awaiting Matt), and whose local date
  has no review yet. Then it asks the runner to start waiting runs.
- **One review per User and date** is the unique index, not the job's logic: two
  ticks on two machines, a tick retried, or a time zone changed mid-morning insert
  one row at most (constitution 3.4). A time zone change can give a day with no
  review or, crossing back, skip one; it never gives two for one date.
- **A missed morning.** If no tick runs between the review time and noon, as when
  Koach is down, that date gets no review, and nothing catches up later (Q5
  default, awaiting Matt): a review at 20:00 that offers to move this morning's
  ride helps nobody.
- **Stopping.** On shutdown the task is cancelled before replies are saved as
  failed; a run it had started is a running reply and is saved failed with the
  rest (R1 TDD 5.7).
- **Load.** One indexed query per hour, and at most a few runs. The runner starts
  at most 2 reviews at once across Users, so a tick never fans out unbounded model
  calls; the rest wait for the next free slot in the same tick.

### 5.3 Checks when claimed

The runner claims a waiting run with a conditional update to `running` (R2 7).
Each check below ends it as `skipped` with its reason and no Turn:

| Reason | When |
|---|---|
| `read_only` | the agent mode is Read only (AGT-20, R2) |
| `no_model_key` | the User has no model key (ADR 0007, R2) |
| `review_off` | the review was turned off after the row was inserted |
| `off_day` | the review's date is an off day (Q6 default, awaiting Matt) |
| `budget_used` | this month's spend has reached the budget (7.3) |
| `too_late` | it is past 12:00 local when claimed, as after a long wait for the person's own reply (Q5 default) |

A skipped run writes nothing and costs nothing. You shows the last review's
outcome (9), so a review skipped for `budget_used` or `no_model_key` is visible
there, never silent.

### 5.4 What the review does and what it may offer (D44)

`agents/daily_review.py` is an offer-only agent, like R2's `agents/suggestions.py`
(ADR 0010): its tools are the catalog's read tools, `read_weather` and
`offer_changes`, and the write wrapper drafts any write in a suggestion Turn
whatever the agent mode (R2 6.2), so a review cannot write on the server's side
either (constitution 2.1).

- **What it reads.** Its instructions name a starting point, not a limit: the
  last 14 days of the log (`read_log`), the next 7 days of plans with their
  outcomes and off days (`read_plans`), the current season with goal status and
  habit progress (`read_season`), the progression rules for any strength session
  recorded since the last review (`read_rules_for_session`, AGT-15), the calorie
  target (`read_calorie_target`), and `read_weather` when a home location is set.
- **What it offers.** Changes the person would plausibly want, each with its
  reason: moving or swapping a planned workout for the weather, next loads under
  a progression rule the last sessions satisfy, easing or keeping a habit target
  that the record shows is out of reach, planned rest after a hard block. Each
  must follow from what it read and name it; the instructions forbid offers about
  anything it did not read, and the person's Instructions and enabled skills
  apply as in every Turn (AGT-23, AGT-24).
- **Each suggestion is a Turn** (AGT-18). In a review, `offer_changes` takes
  `{id, title, message, writes}` as over MCP (R3 6.3), drafts its writes with the
  single dry run, and puts the offer on a Turn of its own whose text is the
  message, with `agent_id` the built-in agent's and `kind = 'suggestion'`, built
  by R3's `services/offers/external.py`. The review's own Turn, which holds its
  reads, is saved `hidden`, so the conversation shows only the suggestions.
- **At most `review_max_suggestions` offers** per review. The next call is refused
  `409 review_limit_reached`, "That's this review's last suggestion", and the run
  ends. The limit is counted with a conditional update on the run's
  `offers_made`, so a model that calls in parallel cannot exceed it.
- **Not on off days, and not on what is recorded.** A write dated on an off day is
  refused `409 off_day` (R2 7); a write that changes an outcome is refused as in
  every offer (constitution 2.2).
- **Not about what is already offered.** The review reads open offers
  (`read_offers`) and its instructions say not to offer the same change again. A
  drafted offer whose writes match an open offer's (R3's `input_digest`) is
  refused `409 already_offered` without a Turn, and counts toward nothing.
- **Quiet when there is nothing to say.** A review that offers nothing ends
  `done` with only its hidden Turn (R2, PRD 11 settled 2026-11-28).
- **Its offers wait.** An open offer from a review stays open, like any offer,
  until the person applies or declines it, or Apply refuses it because what it
  changes has moved on (PROP-4, constitution 2.2). The next morning's review
  reads it as open.
- **Bounds.** The run has R1's whole-reply timeout and `UsageLimits` (at most 12
  model requests and 40 tool calls), and the budget wrapper (7.2).

### 5.5 Failures

A review that fails (a model error, the timeout, the budget reached mid-run, a
cost not reported) ends `failed` with its code. Its hidden Turn stays hidden;
offers it already made stay open, since each was checked whole when drafted. You
shows "Last review: failed on Mon 30 Nov" (9). Nothing retries it; the next
morning's review runs as usual (constitution 1.9, ADR 0010).

### 5.6 Privacy and telemetry

- The review's Turns, replies and tool results are conversation, kept for the
  account's life (PRIV-9) and removed by Delete all my data (ACC-7).
- Spans for a review carry the run's ID and kind, the model, timings, token
  counts, tool names, the cost and the outcome, and never the reply, a message,
  a tool argument or result, the forecast or the place name (constitution 8.2,
  PRIV-2).
- A review sends the model only what its reads returned, as any Turn does
  (PRIV-3). The forecast it reads holds no health data.

## 6. Weather and home location (PRIV-6, ACC-3, D41, D42, ADR 0013)

### 6.1 The provider (Q1 default, awaiting Matt)

PRIV-6 leaves the weather provider to an ADR, and the PRD names it as the owner's
choice. Three real options, as their terms read on 2026-11-29:

| | **Open-Meteo** (recommended) | **MET Norway** (api.met.no Locationforecast 2.0) | **Apple WeatherKit** (REST API) |
|---|---|---|---|
| Cost to Koach | Free for non-commercial use: under 10,000 calls a day, 5,000 an hour, 600 a minute, 300,000 a month. Commercial use needs a paid plan (Standard, 1 M calls a month) | Free for any use, including commercial, within reason; above 20 requests a second needs an agreement | 500,000 calls a month included in the Apple Developer Program ($99 a year); more from $49.99 a month |
| What Koach would use | One forecast per User at most every 3 hours (6.4): a handful of calls a day | The same | The same |
| Terms that bind Koach | CC BY 4.0: "Weather data by Open-Meteo.com", linked, next to where the data shows. Free tier for non-commercial use only; Open-Meteo reads "private ... apps that do not have subscriptions or advertising" as non-commercial and a business's website as commercial | CC BY 4.0 and NLOD: "Data from MET Norway". Every request must carry a User-Agent naming the app and a contact address, or it is refused `403`. Coordinates at most 4 decimals. Locationforecast outside the Nordic region may be repeated at most every 3 hours. The terms must be "read, understood and accepted by a human in authority", and code an AI writes is the human's responsibility | The Apple Weather mark and the legal link to its data sources wherever data shows; alerts unmodified, with their source and link |
| Privacy | Receives the Box's address and the coordinates. Keeps web server logs that may contain coordinates for 90 days, shared with no one. GDPR applies | Receives the Box's address and the coordinates; logs in its own data centre in Oslo | "Location information is used only to provide weather forecasts, is not associated with any personally identifiable information, and is never tracked between requests" |
| What it needs from us | Nothing: no key, no account. The owner confirms Koach's use is non-commercial | A contact email in the User-Agent (an operator setting) and the owner's acceptance of the terms | An Apple Developer Program membership; a WeatherKit private key, its key ID, the Team ID and a Services ID as Box secrets; a signing step for ES256 JWTs |
| Place search for the home location | Its own geocoding API (GeoNames data), same terms, same host family | None: a second provider is needed (Open-Meteo's geocoding, or Nominatim), so a second processor | None in the REST API: a second provider is needed |
| Data | Blends national weather services' models; daily and hourly precipitation probability, temperature, wind; metric on request | MET Norway's own model plus ECMWF; hourly series, symbols; no daily aggregates (Koach would compute them) | Apple Weather; daily and hourly, next-hour rain in some regions, alerts |

**Recommendation: Open-Meteo.** It is the only option that needs nothing from the
owner but a reading of its terms, gives forecast and place search from one
processor, and returns the daily values a review needs (rain probability, rain
amount, high and low, wind) without Koach aggregating hourly series. Koach is a
private app for a few allowlisted people with no subscriptions, payments or
advertising, which is the non-commercial use Open-Meteo's terms describe. **The
owner should confirm that reading;** if Koach ever becomes commercial, the same
code moves to Open-Meteo's paid endpoint with an API key, or to MET Norway,
behind the same adapter (6.4). MET Norway is the fallback: free for any use, but
it needs a contact address in every request, a human's acceptance of its terms,
and a second provider for place search. WeatherKit has the best privacy terms but
the most setup, a yearly fee if the owner does not already hold a membership,
three secrets and JWT signing, and still no place search.

### 6.2 Home location (D42)

```sql
profiles (
  ...,
  home_place_id   bigint,        -- the provider's place ID (GeoNames)
  home_place_name text,          -- "Brooklyn"
  home_place_area text,          -- "New York, United States": admin area and country
  home_latitude   numeric(5,2),  -- the place's own coordinates, rounded to 0.01°
  home_longitude  numeric(6,2)
)
-- all null together, or all set: check
```

- **A place, not a position.** The home location is a city, town or district the
  person picks from a search, stored as that place's published coordinates
  rounded to two decimals, about 1 km (Q2 default, awaiting Matt). It is never the
  device's location, a street address or a postcode, and Koach never asks the
  browser for location. A city is enough for a forecast (PRIV-6), and it is what
  the person sees and chose.
- **Coordinates come only from the provider.** `PATCH /api/profile {home_place:
  {id, name}}` repeats the search for `name` on the server and takes the result
  whose ID is `id`; with none, `422 place_not_found`. A client or agent cannot
  send coordinates, so what is stored is always a named place's, rounded.
- **Clearing.** `PATCH /api/profile {home_place: null}` clears all five columns.
  Setting the same place again writes nothing (constitution 3.4).
- The columns are profile data: audited like the rest of the profile (PRIV-8),
  removed by Delete all my data (ACC-7), and read by `read_profile`, which every
  agent may call, including connected ones (PRIV-5, R3 11).

### 6.3 What leaves Koach, and what never does (ADR 0013)

- **Place search** sends the provider the text the person or agent typed (at most
  60 characters), `count=5` and `language=en`, from the server. Nothing about the
  User goes with it.
- **A forecast** sends the stored coordinates, already rounded to two decimals,
  and the profile's time zone, so daily values follow the person's days (NFR-5).
  Nothing else: no User ID, no health data, no place name (PRIV-6).
- Every call goes from the Box, never from the browser, so the provider never
  sees the person's own address (constitution 5.3).
- **Logs and spans** record the operation (`weather_search`, `weather_forecast`),
  the status, milliseconds and whether the cache answered; never the search text,
  the coordinates or the response. The outbound request's URL, which carries
  them, is dropped from spans as `telemetry.py` already drops query strings, and
  T63 adds a test over captured spans (constitution 8.2).
- **Processors.** The provider receives a city's coordinates, which are personal
  data but not health data, and never health data, so constitution 5.4 is met
  without amending it. You lists it with the processors anyway (PRIV-3): "Open-
  Meteo: your home city only, for forecasts." ADR 0013 records the choice.

### 6.4 The forecast

`services/weather.py`'s `OpenMeteo` adapter calls
`https://api.open-meteo.com/v1/forecast` with:

- `daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max,wind_gusts_10m_max`
- `hourly=precipitation_probability,temperature_2m,weather_code`
- `forecast_days=7`, `timezone=<profile time zone>`, metric units (Celsius, km/h,
  mm), which keeps one request at 10 variables and 7 days: one call in
  Open-Meteo's counting.

The adapter, as `services/openrouter.py`, follows no redirects, waits at most 5
seconds, sends `User-Agent: koach.mattjmcnaughton.com` (which also meets MET
Norway's rule should Koach move), accepts only JSON with the fields above, and
maps failures to fixed codes: `weather_unavailable` (502) for a timeout, a non-200
or a body it cannot read. It never raises with the response in its message.

**Cache.** `weather_forecasts (latitude, longitude, time_zone, fetched_at,
forecast jsonb)`, unique on the first three. A forecast younger than 3 hours is
served from it, which matches MET Norway's minimum and keeps Koach far inside
Open-Meteo's free limits. The table holds no User ID: a cell of a weather model
is not anyone's data, and two Users in one city share it. It is not audited and
not user-owned; rows older than 2 days are deleted by the hourly tick.

**What `read_weather` returns** (`GET /api/weather?days=1..7`, default 7):

```json
{
  "place": "Brooklyn, New York, United States",
  "fetched_at": "2026-11-30T10:41:00Z",
  "attribution": {"text": "Weather data by Open-Meteo.com", "url": "https://open-meteo.com/"},
  "days": [
    {"date": "2026-12-02", "summary": "Rain", "high": 7.5, "low": 3.1,
     "rain_mm": 14.2, "rain_chance": 90, "wind_kmh": 24, "gusts_kmh": 48,
     "hours": [{"time": "06:00", "rain_chance": 85, "temperature": 4.0, "summary": "Rain"}, "…"]}
  ],
  "units": {"temperature": "°C", "rain": "mm", "wind": "km/h"}
}
```

- Values are converted to the person's units for the response (°F, inches, mph
  for `us`; constitution 6.2: converted with exact factors, rounded only for
  display). `summary` is the WMO weather code's plain name from a fixed table in
  `domain/weather.py`.
- A day or value the provider leaves out is `null`, never 0 (constitution 1.1).
- Without a home location the operation is `409 home_location_needed`, "Set your
  home city in You to use the forecast." With the provider down and no cached
  forecast it is `502 weather_unavailable`; a stale cache is never served past 12
  hours.
- The forecast is a read, so it works in every agent mode, for the built-in agent
  and connected agents alike (AGT-21).

### 6.5 Tools and operations

| Operation | Tool | Who |
|---|---|---|
| GET `/api/places?q=` | `search_places` | every agent and the person; 2 to 60 characters, at most 5 results, each `{id, name, area}` |
| PATCH `/api/profile` (gains `home_place`) | `edit_profile` (existing) | the person, or an agent at the person's request, as the agent mode allows (Q11 default, awaiting Matt) |
| GET `/api/weather` | `read_weather` | every agent and the person |

`search_places` is a read: it changes nothing in Koach. An agent asked "my home
is Leeds" searches, picks the result that matches (asking which Leeds when there
are several, in its reply or with a clarifying question), and sets it through
`edit_profile`; in Ask first that is an offer with the line "Set home city to
Leeds, England, United Kingdom", like any profile write.

## 7. The review budget (AGT-16, D45, ADR 0014)

### 7.1 What it counts

The budget counts only the daily review's model calls. The person's own replies,
R2's progression suggestions and connected agents spend the same model key but
count toward nothing here (PRD: "its own monthly budget"). The month is a calendar
month in the profile's time zone (NFR-5), and spend is OpenRouter's reported cost
for each call, in US dollars (AGT-16). A provisioned key's own limit also caps it
(ADR 0007), as it caps everything.

### 7.2 Recording each call's cost

```sql
model_spend (
  id, user_id,
  suggestion_run_id uuid not null,   -- the review the call belongs to
  response_id text not null,         -- OpenRouter's generation ID; unique (suggestion_run_id, response_id)
  cost_usd numeric(10,6) not null,
  local_month date not null,         -- the first of the month, in the profile's time zone when recorded
  created_at
)
```

- **At the seam.** A review's model is `resolve_model(role, key)` wrapped by
  `SpendRecordingModel` in `services/models.py`, a pydantic-ai `WrapperModel`. For
  each response it reads `provider_details["cost"]`, which pydantic-ai's
  OpenRouter model fills from OpenRouter's usage, and inserts a row `on conflict
  do nothing`, so a response is counted once even if the request is retried
  (constitution 3.4). Koach asks OpenRouter to include usage in every response.
- **Before each request** the wrapper reads the month's spend and refuses the
  request when it has reached the budget; the run ends `failed` with
  `budget_used`. A review can therefore pass its budget by at most the one
  response that crossed it, a few cents, and You shows the real figure (Q9
  default, awaiting Matt).
- **Unknown is not zero.** A response with no reported cost is never counted as
  free (constitution 1.1): the wrapper refuses the next request, the run ends
  `failed` with `cost_unreported`, and reviews stop until the person turns the
  review off and on again in You, which says why (Q10 default, awaiting Matt).
- **Rows are the User's** data: deleted with the User, never shown as a log, and
  not audited, since they record a provider's charge rather than a write the
  person or an agent made.

### 7.3 When the budget is used up

- The claim check (5.3) compares the month's sum of `cost_usd` with
  `review_budget_usd`; at or over it the run is `skipped` with `budget_used`, so a
  used-up budget spends nothing more that month.
- You reads "Spent $10.02 of $10.00 in November. The daily review stops until 1
  December." The conversation keeps working while the key has spend left
  (AGT-16).
- Raising the budget mid-month lets the next morning's review run; lowering it
  below the month's spend stops it. The budget is a setting, not a balance:
  nothing carries over.
- With the stub model, which reports a cost from configuration, T66 runs a week
  of reviews in a test and sees the eighth skipped (10).

## 8. Settings and the built-in agent in R4

### 8.1 The review's settings (UI-8, D46)

`GET /api/daily-review` returns the settings, this month's spend, the budget's
state and the last review's date and outcome. `PUT /api/daily-review {enabled,
time, max_suggestions, budget_usd}` sets them; setting the same values again
writes nothing. Both are on `PERSON_ONLY` (Q4 default, awaiting Matt): the review
spends the person's money and starts agent work nobody asked for, like the model
key and the agent mode (AGT-22, constitution 4.1), so no agent can turn it on,
raise its budget or move it. An agent asked to change them says to do it in You.
`docs/api.md` lists both; `test_catalog.py`'s parity check holds because they are
on `PERSON_ONLY`.

### 8.2 The built-in agent

R1 to R3 TDD 8 hold. `agents/instructions.py` gains, in R4:

- `read_weather` for questions about training outdoors, and `search_places` with
  `edit_profile` when the person names their home city.
- Never to say a forecast is certain; to name the day and the figure it read.

`agents/daily_review.py`'s instructions are its own (5.4): read first, offer at
most the limit, give each offer a one- or two-sentence message that names what it
read ("Wednesday: 90% rain, 14 mm"), never repeat an open offer, and say nothing
when nothing is worth saying.

External agents get `read_weather` and `search_places` through the shared catalog
(D15). They do not run the daily review (AGT-16), and its settings stay off MCP.

## 9. Frontend

R1 to R3 TDD 9 hold, with `docs/product/design.md`'s Layout: every screen at
390 × 844 first and at 1440 × 900, with the sidebar where the tabs are. R4 adds:

- **You › Profile › Home city.** A row reading the place ("Brooklyn, New York,
  United States") or "Not set", which opens a sheet (a bottom sheet on a phone, a
  centred dialog from `md`): a search field, up to 5 results as rows with name and
  area, and Remove when one is set. One line under the field: "Koach sends only
  this city to Open-Meteo, for forecasts." States: empty, searching, results, no
  results ("No places match"), provider unavailable (the field keeps its text,
  NFR-3), saved.
- **You › Daily review**, a card below the agent mode: the switch, the time, the
  most suggestions and the monthly budget, each as a row that opens its picker;
  "Spent $2.14 of $10.00 in December" in ink, or, once used up, in honey with
  "The daily review stops until 1 January." (UI-4: honey for over, never red);
  "Last review: Mon 30 Nov, 1 suggestion", "Last review: none needed", "Last
  review: skipped, no model key" or "Last review: failed on Mon 30 Nov". With no
  model key, the card says the review needs one and links to it. With no home
  city, one quiet line: "Set a home city for weather in reviews."
- **The conversation.** A review's suggestion Turn shows "Daily review · Mon 30
  Nov" above the message, in the agent's place, then the offer card as in R2. A
  forecast read is a quiet "Looked at the forecast for Brooklyn" line whose detail
  lists the days it read and carries the attribution link, "Weather data by
  Open-Meteo.com" (CC BY 4.0).
- **Today** is unchanged: its offer line already covers a review's offers (UI-2),
  and it shows no weather (Q12 default, awaiting Matt).
- **Processors** in You gain the weather line (6.3).

## 10. Testing and release gates

R1 to R3 TDD 10 hold: integration tests on Postgres 16 with a fresh database
each, the stub model's scripted replies, a repeat test for every write and a
two-connection test for every concurrent rule, Playwright at 390 × 844 and
1440 × 900 with one inspected screenshot per state the ticket names, accanto-style
counterfactual proofs (with the harness frozen, each named mutation must fail a
named assertion and pass once restored, recorded in the pull request), and `just
gate-expensive` as the merge gate. R4 adds:

- **A clock.** The job and the claim take `now` from an injected clock, so tests
  step through days, months, time zones and the noon cut-off without sleeping.
  The job's random minute is injected too.
- **A fake provider.** `OpenMeteo` takes an `httpx` transport, as
  `OpenRouterKeys` does; tests serve recorded, synthetic responses (constitution
  5.6). One test marked `external` calls the real API for a fixed public place.
- **A stub that costs.** The stub model reports a cost per response from
  configuration (default $0.01), or none, so the budget's rules run without a
  provider.
- **A telemetry test** that runs a review with a forecast and a place search with
  spans captured and finds no reply, message, write argument, search text,
  coordinate or place name in any of them.

**Release gate.** R4 is done when T70's flow passes and, on production with the
owner's own account and model key: the review posts in the conversation on
schedule each morning for a week, at least one suggestion is applied in the Home
Screen app, and with the budget set to $1 for the last days it stops and You says
so (PRD exit criterion). The owner keeps screenshots of a review's suggestion in
the conversation, You › Daily review with spend, and the stopped state.

## 11. Room left for Notifications and R5

- **Notifications** reuse the hourly job: the same tick inserts reminder sends
  with their own claim index (NOTE-9). "Suggestions ready" reads the count of a
  review's offers from the run (`offers_made`) once it ends `done`, and words
  only the count (NOTE-2, NOTE-6). Nothing in R4 sends anything.
- **R5 pause:** a review on a paused date is skipped like an off day, since every
  day in a pause is an off day (R2 11), so no new code is needed; a review's
  offers never touch a paused date for the same reason.
- **Another weather provider:** `services/weather.py` is the only caller, and its
  response shape is Koach's, so a move to Open-Meteo's paid endpoint, MET Norway
  or WeatherKit changes the adapter, its settings and ADR 0013's successor, not
  the tools.
- **Evals:** a review's runs and spend are stored, so a later eval can count how
  many reviews offered, and how many offers were applied, without reading text.

## 12. Workstreams and order

Each ticket below is one pull request, numbered from T63 so the earlier releases'
numbers stay unique (D48). **Owns** lists the files it creates or changes; two
tickets in the same wave never own the same file, and a file two of them change is
listed under **Shares** in both. **Proof** is what must pass before merge, beyond
`just gate-expensive`. **Counterfactual** is the accanto-style proof (10). Paths
follow the earlier TDDs: under `src/koach/` unless they start with `tests/`,
`docs/` or `alembic/`; `fe/` is `src/koach/web/frontend/src/`. Where an R2 or R3
file has not landed yet, a ticket names the role it plays; the pull request
records the exact path.

**Files every ticket may touch**: the earlier TDDs' lists, and `docs/mcp.md` and
`docs/api.md` (one section per ticket).

**New operations and their tools:**

| Ticket | Operation | Tool |
|---|---|---|
| T63 | GET `/api/places` | `search_places` |
| T63 | PATCH `/api/profile` (gains `home_place`) | `edit_profile` (existing) |
| T63 | GET `/api/weather` | `read_weather` |
| T64 | GET `/api/daily-review`, PUT `/api/daily-review` | `PERSON_ONLY`: the review spends the person's money (Q4 default) |

**Waves.** A ticket starts once everything it depends on has merged. T63 and T64
can start now.

| Wave | Tickets |
|---|---|
| 1 | T63, T64 |
| 2 | T65, T66, T67 |
| 3 | T68, T69 |
| 4 (R4 done) | T70 |

**R2 and R3 tickets not yet landed that R4 tickets depend on:**

| R4 ticket | Waits on |
|---|---|
| T63 | none (R2 T44's profile is on `main`) |
| T64 | none |
| T65 | T63 |
| T66 | T63, T64; R2 T51 (suggestion runs and the runner), R2 T50 (progression rules, for `read_rules_for_session`); R3 T59 (an offer on a Turn of its own, `input_digest`) |
| T67 | T64 |
| T68 | T66; R2 T41 (offer cards) |
| T69 | T66 |
| T70 | every R4 ticket; R3 T62 (and so every R2 and R3 ticket) |

### Wave 1

**T63 Home location and the forecast.** Section 6, D41, D42, ADR 0013, ACC-3,
PRIV-6, PRIV-3, constitution 1.1, 5.4, 6.2, 8.2.
- Depends on: R2 T44 (landed).
- Owns: `services/weather.py`, `domain/weather.py` (WMO codes, unit conversion
  of forecasts), `routers/weather.py`, `routers/places.py`, `dtos/weather.py`,
  `models/weather_forecasts.py`, the migration (home location columns and their
  check, `weather_forecasts`), `services/tools/weather.py`,
  `tests/unit/test_weather_domain.py`, `tests/integration/test_weather.py`,
  `tests/integration/test_home_location.py`,
  `docs/adrs/0013-forecasts-from-open-meteo-for-a-city-level-home-location.md`
  (status update). Shares: `models/profiles.py`, `services/profile.py`,
  `dtos/profile.py` (`home_place`), `services/tools/__init__.py` (the two tools),
  `config.py` (the provider's base URLs), `telemetry.py` (outbound URLs),
  `app.py`.
- Proof, with the fake transport:
  - search "Brooklyn" returns at most 5 results with `{id, name, area}`; setting
    one stores its coordinates rounded to 0.01° (40.6501 → 40.65, −73.9496 →
    −73.95) and the name and area; setting it again writes nothing; a `name`
    whose search lacks `id` is `422 place_not_found`; a body with `latitude` is
    `422`; clearing nulls all five columns;
  - the forecast request carries exactly the rounded coordinates, the profile's
    time zone and the variables in 6.4, and nothing else; a second read within 3
    hours is served from the cache with no request, and one after 3 hours fetches;
    two Users in the same place share one cached row;
  - a `us` profile reads °F, inches and mph (7.5 °C → 45.5 °F, 14.2 mm → 0.56 in,
    24 km/h → 14.9 mph); a value the provider leaves out is `null`;
  - no home location is `409 home_location_needed`; a timeout, a 500 and an
    unreadable body each give `502 weather_unavailable` with a cache older than
    12 hours, and the cached forecast with one younger;
  - `read_weather` and `search_places` run in Read only; `edit_profile` with
    `home_place` is refused in Read only, drafted with its line in Ask first, and
    runs in Apply directly; over `/mcp` both tools work with a key;
  - telemetry: spans over a search and a forecast hold no search text,
    coordinate or place name; the audit log records the profile change;
  - Delete all my data clears the home location; the cache keeps no User ID.
- Counterfactual: storing the result's coordinates unrounded, accepting
  coordinates from the request body, sending the place name in the forecast
  request, counting a missing value as 0, and recording the outbound URL in spans
  each fail a named assertion above.
- Builds to the defaults of Q1, Q2 and Q11, awaiting Matt.

**T64 The hourly job, review settings and the budget ledger.** Sections 5.1,
5.2, 7, 8.1, D43, D45, D46, ADR 0014, AGT-16, NFR-5, constitution 1.1, 3.4, 4.4.
- Depends on: R1 T19a (model keys) and T05 (the model seam), landed.
- Owns: `services/scheduler.py`, `services/review_budget.py`,
  `models/model_spend.py`, `routers/daily_review.py`, `dtos/daily_review.py`, the
  migration (the review's settings on `profiles`, `model_spend`),
  `tests/unit/test_review_schedule.py`, `tests/integration/test_scheduler.py`,
  `tests/integration/test_review_budget.py`,
  `docs/adrs/0014-the-daily-review-runs-from-an-hourly-job-on-its-own-budget.md`
  (status update). Shares: `services/models.py` (`SpendRecordingModel`),
  `services/models_stub.py` (a reported cost), `models/profiles.py`,
  `services/tools/__init__.py` (the settings on `PERSON_ONLY`), `app.py` (the
  job in the lifespan), `config.py` (the stub's cost).
- The job's insert targets R2 T51's `suggestion_runs`. If T51 has not merged,
  T64 builds the due-review query and the clock and leaves the insert to T66;
  the pull request says which.
- Proof, with the clock:
  - due reviews, worked independently: New York at 05:29 local is not due and at
    05:30 is; Auckland's 05:30 on Tue 1 Dec is 16:30 UTC on Mon 30 Nov and
    reviews 1 Dec; a review time of 07:00 at 06:45 is not due; 12:00 local is not
    due (Q5 default); a review off is never due;
  - two job ticks on two connections at once insert one review for a User and
    date; a time zone change from New York to London at 09:00 New York time on
    the same date inserts no second review for it;
  - the budget: three responses costing $0.01, $0.02 and $0.03 sum to $0.06 for
    November; the same response ID recorded twice counts once; a response at
    23:50 on 30 Nov in New York (04:50 UTC 1 Dec) counts toward November; with
    $9.99 spent the next request goes ahead and, once a $0.04 response lands, the
    one after is refused with `budget_used`; a response with no cost refuses the
    next request with `cost_unreported`;
  - settings: `PUT /api/daily-review` sets each setting; values out of range are
    `422`; repeating writes nothing; every agent credential is refused on both
    routes, and no tool exists for them; the parity test passes;
  - the stub reports its configured cost and none when configured so; production
    still refuses the stub.
- Counterfactual: dropping the unique index (two ticks insert two), summing spend
  by UTC month, counting a missing cost as zero, and checking the budget only at
  the claim and not before each request each fail a named assertion above.
- Builds to the defaults of Q3 to Q5, Q9, Q10 and Q14, awaiting Matt.

### Wave 2

**T65 Home city on screen.** Section 9, ACC-3, PRIV-3, PRIV-6, UI-8, NFR-3.
- Depends on: T63.
- Owns: `fe/features/you/HomeCityRow.tsx`, `fe/features/you/HomeCitySheet.tsx`,
  `fe/tests/e2e/home-city.spec.ts`. Shares: R2's profile section in You (the row),
  `fe/features/you/ProcessorsCard.tsx` (the weather line).
- Proof: Vitest for the sheet's states; Playwright with the fake provider at 390 ×
  844 and 1440 × 900, screenshots of Not set, searching, results, no results,
  provider unavailable with the text kept, and saved; Remove asks once and clears;
  the processors list shows the weather line; every control is at least 44 points.
- Builds to the default of Q2, awaiting Matt.

**T66 The daily review.** Sections 5.2 to 5.6, D44, ADR 0010, ADR 0012, AGT-15,
AGT-16, AGT-18, AGT-19, PLAN-9, constitution 1.9, 2.1, 2.2, 3.4, 8.2.
- Depends on: T63, T64; R2 T50, T51; R3 T59.
- Owns: `services/daily_review.py`, `agents/daily_review.py`, the migration
  (`suggestion_runs.review_date`, `offers_made`, the claim index and check),
  `tests/integration/test_daily_review.py`. Shares: `services/suggestion_runs.py`
  (the kind, its checks and the 2-at-once limit), `models/suggestion_runs.py`,
  `services/scheduler.py` (inserting the run), R3's `services/offers/external.py`
  (an offer on a Turn of its own for the built-in agent's ID), `services/tools/offers.py`
  (`offer_changes`'s shape in a review, `review_limit_reached`, `already_offered`),
  `services/conversation.py` (the review's hidden Turn).
- Proof, with scripted stub replies and the clock:
  - the worked example in 3: a planned ride on a 90% rain day with a home location
    gives one visible suggestion Turn with the message and one offer moving the
    ride, the review's own Turn hidden; Yes moves it; spend is recorded;
  - a stub that offers 4 times with `max_suggestions` 3 makes 3 offers and the 4th
    is `409 review_limit_reached`; two parallel calls at the limit make one;
  - a stub with nothing to offer leaves one hidden Turn and nothing shown;
  - each skip reason in 5.3 ends `skipped` with no Turn and no spend: Read only, no
    model key, turned off after insert, an off day (Q6 default), the budget used,
    and a claim after 12:00;
  - a write on an off day is `409 off_day`; an offer matching an open one is `409
    already_offered` with no Turn; a write tool other than `offer_changes` is
    drafted, never run, in Apply directly;
  - a review killed mid-run reads failed after the timeout, keeps the offers it
    made open, and nothing reruns it; the next date's review runs;
  - a week with the clock: seven mornings give seven reviews; with the budget at
    $7 and the stub costing $1.00 a review, the eighth is `skipped` `budget_used`;
  - telemetry: spans over a review hold no reply, message, write argument or
    forecast.
- Counterfactual: letting the review agent run writes directly in Apply directly,
  dropping the off-day check at claim, counting the limit in memory instead of
  with the conditional update (two parallel calls make two past the limit), and
  showing the review's own Turn each fail a named assertion above.
- Builds to the defaults of Q5 to Q8 and Q13, awaiting Matt.

**T67 The daily review's settings on screen.** Sections 8.1, 9, UI-4, UI-8,
AGT-16.
- Depends on: T64.
- Owns: `fe/features/you/DailyReviewCard.tsx`, `fe/tests/e2e/daily-review-settings.spec.ts`.
  Shares: `fe/routes/you.tsx` (the card's place below the agent mode).
- Proof: Vitest for the spend line's wording and colour (ink under budget, honey
  at or over, never red); Playwright at both sizes with seeded spend, screenshots
  of on with spend, used up, off, no model key, no home city, and each last-review
  line (a suggestion, none needed, skipped, failed); changing each setting saves
  and survives a reload; every control is at least 44 points.
- Builds to the defaults of Q3, Q4, Q14 and Q15, awaiting Matt.

### Wave 3

**T68 The review and the forecast in the conversation.** Section 9, AGT-2,
AGT-18, UI-2.
- Depends on: T66; R2 T41.
- Owns: `fe/tests/e2e/daily-review.spec.ts`. Shares:
  `fe/features/conversation/TurnItem.tsx` (the "Daily review · <date>" label),
  the read line component (the forecast line and its attribution).
- Proof: Playwright at both sizes with a review run seeded through the stub:
  screenshots of a review's suggestion Turn with its card, two suggestions from
  one review in order, a forecast read with its detail and attribution link, and
  Today's line "Koach has an offer" opening the newest; the review's hidden Turn
  never shows; a message with Markdown and HTML shows as plain text.
- Builds to the default of Q12, awaiting Matt.

**T69 Weather and the review in the agents' instructions.** Section 8.2, D44,
AGT-15, AGT-16.
- Depends on: T66.
- Owns: `tests/integration/test_review_instructions.py`. Shares:
  `agents/instructions.py`, `agents/daily_review.py` (its instructions), `mcp.py`
  (the server instructions gain `read_weather` and `search_places`).
- Proof: the instructions name each read in 5.4, the limit and the rule against
  repeating an open offer, with snapshot tests of the rendered prompt blocks
  (never of model output); with the stub, "my home is Leeds" searches, asks which
  Leeds when there are two, and sets it through `edit_profile`; one `external`
  test runs a review against a live model on synthetic data and records whether it
  offered, without a pass mark (NFR-2: no quality bar).
- Builds to the default of Q11, awaiting Matt.

### Wave 4

**T70 R4 acceptance.** PRD R4 exit criterion, 10.
- Depends on: every R4 ticket; R3 T62.
- Owns: `tests/e2e/r4/`.
- Proof: a Playwright flow on the phone viewport with the clock, the fake provider
  and the stub costing $1.00 a review: the person sets a home city and a $7
  budget; seven
  mornings each post the review's suggestion in the conversation at or after
  05:30 local; the person applies one from Today's line; the eighth morning posts
  nothing and You reads that the budget is used and the review stops until the
  1st; raising the budget lets the next morning's review run. Then the release
  gate in 10, on production, by the owner.

## Open questions for the owner

Product decisions the PRD did not settle. With the owner away and overnight work
authorized through R4, each takes the AI's recommendation as a **default
(recommendation), awaiting Matt**. Builders build to the default; the owner can
veto any, and a veto changes this table, the body where the default is marked,
and the tickets named. The PRD, `CONTEXT.md` and `design.md` carry the same
defaults, labelled the same.

| # | Question | Default (recommendation), awaiting Matt | Tickets built to it |
|---|---|---|---|
| Q1 | Which weather provider? (PRD 11, Still open 1; PRIV-6) | **Default, awaiting Matt:** Open-Meteo, for forecasts and place search: free for non-commercial use, no key or account, CC BY 4.0 attribution. Matt confirms Koach's use is non-commercial. MET Norway is the fallback, WeatherKit the option with the best privacy terms and the most setup (6.1, ADR 0013) | T63 |
| Q2 | How precise is the home location, and where does it come from? | **Default, awaiting Matt:** A city, town or district the person picks from a search, stored as its published coordinates rounded to 0.01° (about 1 km). Never the device's location, an address or a postcode (6.2) | T63, T65 |
| Q3 | Is the daily review on by default? It spends the person's money unasked | **Default, awaiting Matt:** On, with the PRD's starting values, for everyone with a model key, from the first morning after it deploys; one switch in You turns it off. The alternative, off until turned on, is safer for spend but means nobody sees it without looking | T64, T67 |
| Q4 | Can an agent change the review's settings, such as raising its budget? | **Default, awaiting Matt:** No: they are person-only, like the model key and the agent mode, because they spend the person's money and start agent work nobody asked for. Agents may read the outcome in conversation but not change it | T64, T67 |
| Q5 | When is a review too late to be useful? | **Default, awaiting Matt:** A review is inserted only between its time and 12:00 local, and skipped `too_late` if claimed after noon; a missed morning is not caught up. Review times are 04:00 to 11:00 in 30-minute steps | T64, T66 |
| Q6 | Does the review run when today is an off day? AGT-16 says it never touches one | **Default, awaiting Matt:** No: an off day is skipped, as R2 skips a progression suggestion on one (PLAN-9). It still runs on the days around it, and none of its writes may be dated on an off day | T66 |
| Q7 | Should the review run on a day the person has already talked to Koach? | **Default, awaiting Matt:** Yes: the review reads the log as it stands and does not repeat open offers; a person's reply only delays it while that reply runs | T66 |
| Q8 | What may the review suggest? | **Default, awaiting Matt:** Anything an offer may contain (PROP-5), when it follows from what it read and names it: weather moves, progression loads, habit target changes, planned rest. Never an outcome, never on an off day, never what is already open (5.4) | T66 |
| Q9 | May a review pass its budget? | **Default, awaiting Matt:** By at most the one model response that crossed it, a few cents; the next request is refused and You shows the real total. Stopping exactly at the budget would need a price per request in advance, which OpenRouter does not give | T64 |
| Q10 | What if OpenRouter reports no cost for a review's call? | **Default, awaiting Matt:** It is never counted as free (constitution 1.1): the review stops with `cost_unreported`, and reviews stay stopped until the person turns the review off and on again in You, which says why | T64 |
| Q11 | Can an agent set the home location? | **Default, awaiting Matt:** Yes, at the person's request, through `search_places` and `edit_profile`, as the agent mode allows (ADR 0008); it is profile data like units and time zone | T63, T69 |
| Q12 | Should Today show the weather? | **Default, awaiting Matt:** No: weather reaches the person only through the agent's replies and the review's suggestions. A forecast card would be the first thing on Today the person did not plan or record (UI-11) | T68 |
| Q13 | How far back and ahead does the review read? | **Default, awaiting Matt:** The last 14 days of the log and the next 7 days of plans and forecast, as a starting point named in its instructions, not a limit on its reads | T66 |
| Q14 | What ranges may the person set? | **Default, awaiting Matt:** At most 1 to 3 suggestions (the PRD's 3 is the cap), and a monthly budget of $1 to $50 in whole dollars | T64, T67 |
| Q15 | What does You say about the last review? | **Default, awaiting Matt:** One line: its date and how many suggestions, "none needed", "skipped" with the reason in plain words, or "failed". No history of reviews | T67 |

## Decisions

Each shows the AI's recommendation, adopted as a **default (recommendation),
awaiting Matt**: builders build to them, and the owner can veto any. Approved
choices will be marked **Approved** with the date.

| # | Decision | Status |
|---|---|---|
| D41 | The weather provider | **Default (recommendation), awaiting Matt:** Open-Meteo for forecasts and place search, called only from the server through `services/weather.py`, attributed as CC BY 4.0 asks, cached for 3 hours by place (6.1, 6.4, ADR 0013) |
| D42 | Home location | **Default (recommendation), awaiting Matt:** a searched place's ID, name, area and coordinates rounded to 0.01° on the profile; coordinates only ever from the provider; only the rounded coordinates and the time zone leave Koach, and never in logs (6.2, 6.3, ADR 0013) |
| D43 | The scheduled job | **Default (recommendation), awaiting Matt:** an hourly asyncio task per process at a random minute, inserting due reviews as waiting suggestion runs; one review per User and local date by a unique index; between the review time and noon only, never caught up (5.2, ADR 0014) |
| D44 | A review's shape | **Default (recommendation), awaiting Matt:** one offer-only run with a hidden Turn for its reads, and each suggestion an `offer_changes` call with a message, on a visible Turn of its own (R3's mechanism), up to the person's limit counted in the database (5.4) |
| D45 | The budget | **Default (recommendation), awaiting Matt:** OpenRouter's reported cost per response, recorded once at the model seam into `model_spend` against the profile's local month; checked at the claim and before every request; a missing cost stops the review (7, ADR 0014) |
| D46 | Review settings are person-only | **Default (recommendation), awaiting Matt:** `GET` and `PUT /api/daily-review` on `PERSON_ONLY`; no tool (8.1) |
| D47 | Weather tools | **Default (recommendation), awaiting Matt:** `read_weather` and `search_places` are catalog reads for every agent; `edit_profile` gains `home_place` (6.5) |
| D48 | Ticket numbering | **Default (recommendation), awaiting Matt:** R4 tickets are T63 onward, after R3's T57 to T62 |

### Changes applied to other documents

On 2026-11-29, for the defaults above, each labelled "default (recommendation),
awaiting Matt" where it appears: the PRD (AGT-16 for Q3 to Q6, Q9, Q10 and Q14;
PRIV-6 and ACC-3 for Q1, Q2 and Q11; UI-8 for Q4; Still open 1 marked with the
default; and a settled entry in section 11), `CONTEXT.md` (Daily review, Review
budget and Home location added; Profile and Suggestion run updated), `design.md`
(the Daily review card, the home city sheet and the review's Turn label), and the
ADR index. ADRs 0013 and 0014 carry the same status. Not changed: the
constitution, whose 5.4 is met because the weather provider receives no health
data (6.3); the R2 and R3 TDDs, whose section 11s leave this to R4 (this
document's 4 names the one thing R4 needs from R3's T59); and `docs/api.md` and
`docs/mcp.md`, which each ticket updates in its own section.
