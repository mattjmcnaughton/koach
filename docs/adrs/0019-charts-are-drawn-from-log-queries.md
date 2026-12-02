# Charts are drawn from log queries, never from numbers an agent sends

**Status:** accepted (2026-12-02), with the core refactor plan Matt approved · **Builds on:** ADR 0008, ADR 0017
**Applies to:** T86 onward · **Constitution:** 1.1, 1.6, 3.3, 4.3 · **Plan:** core refactor 4.6, T86, T87

Matt asked for charts in the agent's replies. An agent that drew whatever
numbers it wrote could show a squat the log never held, and a chart looks more
certain than a sentence.

**Decision.**
- **The agent asks by query.** `show_chart` takes what to chart (a kind, the
  goal, exercise or habit, and a date range) and no values. The server runs
  the same read as `GET /api/series` (T87), so the chart counts from a goal's
  start, reads only finished sessions, and draws a day with no reading as a gap.
- **The shown series is kept on its tool call's reply** (`tool_calls.reply`,
  no migration), never cut, and the chat draws it with the app's own `Chart`.
  A replayed Turn shows the chart as it was that day, labelled "As of". The
  model, which already read it, sees it again within the usual 16,000-character
  replay cap, so a long chart doesn't weigh on every later Turn.
- **It is a read**, allowed in every agent mode, and shares `GET /api/series`
  with `read_series`; the catalog test allows that pairing only for a tool that
  shows its read. Over MCP it returns the series, for the outside agent to draw,
  and Koach shows the same card in that agent's conversation.
- **Replies render a safe Markdown subset**: paragraphs, bold, italic, lists,
  tables, inline code, and links to https URLs or Koach screens. HTML and other
  link schemes stay text. An outside agent's words stay plain (TDD R3 Q3).

**Options considered.** The agent sends points (fast to build, but it can draw
what the log doesn't hold); a chart that rereads the log when shown again (a
replay would change under the words that described it).

**Consequences.** A chart card can't contradict the log on the day it was
shown. `SeriesOut` is now also a stored snapshot: it may only grow optional
fields, and a stored chart that no longer parses draws nothing rather than
failing its conversation. Markdown and links share one parser
(`markdownBlocks.ts`) with SafeText, whose patterns must stay linear on long
lines. Its look sits in the `--chart-card-*` and `--md-*` tokens.
