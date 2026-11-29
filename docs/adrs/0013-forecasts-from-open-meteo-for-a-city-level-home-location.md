# Forecasts come from Open-Meteo, for a city-level home location

**Status:** default (recommendation), awaiting Matt: proposed by the AI 2026-11-29 and adopted as the default R4 builds to while the owner is away; the owner may veto it, and the provider is the owner's choice (PRD 11); built in T63 on 2026-11-29, so a veto now changes `services/weather.py` alone · **Builds on:**
ADR 0008
**Applies to:** R4 onward · **Constitution:** 1.1, 5.3, 5.4, 6.2, 8.2 · **PRD:** PRIV-3, PRIV-6, ACC-3, AGT-16, `read_weather` · **TDD:** [R4](../technical/tdd-r4.md) 6, D41, D42, Q1, Q2

The daily review reads the weather to offer, say, moving a ride out of the rain
(AGT-16). PRIV-6 says the weather tool sends only the home location, never health
data, that a city is enough, and that an ADR chooses the provider and the
precision before the tool is built. R2 left the home location out of the profile
until then (TDD R2 Q5).

**Decision.**
- **Provider: Open-Meteo,** for the forecast and for place search, from the
  server only. Its free tier is for non-commercial use, which covers a private
  app for a few allowlisted people with no subscriptions, payments or
  advertising; the owner confirms that reading. Its data is CC BY 4.0, so Koach
  shows "Weather data by Open-Meteo.com", linked, wherever a forecast shows.
- **The home location is a place, not a position:** a city, town or district the
  person picks from a search, stored as the place's ID, name, area and published
  coordinates rounded to 0.01° (about 1 km). Koach never asks for the device's
  location, an address or a postcode, and a client or agent cannot send
  coordinates: the server takes them from the provider's result.
- **What leaves Koach:** a search's text, or a forecast request with the rounded
  coordinates and the profile's time zone. No User ID, no health data, no place
  name in a forecast request. Every request comes from the Box, so the provider
  never sees the person's own address.
- **What is recorded:** forecasts are cached by place for 3 hours, with no User
  ID. Logs and spans record the operation, status and timing only, never the text,
  coordinates or response.
- **One adapter** (`services/weather.py`) is the only caller, so a change of
  provider changes it alone.

**Considered options**
- *MET Norway (api.met.no):* free for any use, including commercial. Rejected as
  the default only because it needs a contact address in every request, a
  human's acceptance of its terms, a second provider for place search, and daily
  values computed from hourly series. It is the fallback if Koach's use stops
  being non-commercial.
- *Apple WeatherKit (REST):* the strongest privacy terms, and 500,000 calls a
  month with the Apple Developer Program. Rejected as the default for its setup:
  a $99 yearly membership if the owner has none, a private key, key ID, Team ID
  and Services ID as secrets, ES256 JWT signing, Apple's attribution marks, and
  still no place search.
- *The device's location from the browser:* rejected. It is more precise than a
  forecast needs, changes as the person travels, and would ask a permission at a
  moment nobody chose.
- *A typed city name sent with each forecast request:* rejected. It leaks what the
  person typed on every request and cannot be cached by place.

**Consequences**
- `profiles` gains the five home location columns; `read_weather` and
  `search_places` join the catalog; `edit_profile` takes `home_place`.
- You lists Open-Meteo among the processors, as receiving the home city only.
  Constitution 5.4 needs no amendment, since no health data reaches it.
- If the owner reads Koach's use as commercial, Koach moves to Open-Meteo's paid
  endpoint with an API key as a Box secret, or to MET Norway, in a superseding
  ADR.
