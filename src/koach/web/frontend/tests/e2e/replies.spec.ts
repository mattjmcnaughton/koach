import { type Browser, type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";

// Markdown and charts in the agent's replies (T86, plan 4.6) against the real
// backend with the stub model, never a real one. "[stub-calls]" makes the stub
// call show_chart with a query; "[stub-reply]" scripts its Markdown words. A
// route cuts those cues from what the screen shows. Synthetic data only.

const zone = "America/New_York";
const DAY = 86_400_000;
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const isoIn = (days: number) =>
  new Date(Date.parse(`${today}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);
const START = -21;

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-replies-${name}.png`),
    animations: "disabled",
  });
}

const cut = (text: string) => text.replace(/\s*\[stub-[\s\S]*$/, "");

async function freshUser(browser: Browser) {
  const user = `replies-${test.info().project.name}`;
  const newPage = () =>
    browser.newPage({
      storageState: { cookies: [], origins: [] },
      timezoneId: zone,
      locale: "en-US",
    });
  const first = await newPage();
  await signInAs(first, user);
  await landsOnToday(first);
  const erased = await first.request.post("/api/delete-all-my-data", {
    headers: { Origin: new URL(first.url()).origin },
  });
  expect(erased.ok()).toBe(true);
  await first.close();
  const page = await newPage();
  await signInAs(page, user);
  await landsOnToday(page);
  await page.route(/\/api\/conversations(\/[^/?]+)?(\?|$)/, async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const body = await response.json();
    for (const turn of body.turns ?? []) if (turn.text) turn.text = cut(turn.text);
    if (body.title) body.title = cut(body.title);
    for (const row of body.conversations ?? []) {
      row.title = cut(row.title);
      if (row.preview?.text) row.preview.text = cut(row.preview.text);
    }
    await route.fulfill({ response, json: body });
  });
  return page;
}

async function api(page: Page, method: "post" | "patch" | "put", path: string, data: object) {
  const response = await page.request[method](path, {
    data,
    headers: { Origin: new URL(page.url()).origin },
  });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

/** A squat goal from 21 days ago, an earlier heavier set, and five since. */
async function seed(page: Page) {
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  await api(page, "put", "/api/agent-mode", { agent_mode: "apply_directly" });
  const exercises = await (await page.request.get("/api/exercises")).json();
  const squat = exercises.exercises.find((e: { name: string }) => e.name === "Back squat").id;
  const season = await api(page, "post", "/api/seasons", {
    id: crypto.randomUUID(),
    name: "Winter strength",
    starts_on: isoIn(-28),
    current: true,
  });
  const goal = (body: object) =>
    api(page, "post", "/api/goals", {
      id: crypto.randomUUID(),
      season_id: season.id,
      started_on: isoIn(START),
      ...body,
    });
  const strength = await goal({
    title: "Squat 275 × 5",
    kind: "reach",
    reads: "personal_record",
    direction: "at_least",
    threshold: "275",
    load_unit: "lb",
    exercise_id: squat,
    reps: 5,
    first_system: { id: crypto.randomUUID(), title: "Get stronger" },
  });
  const tenK = await goal({
    title: "10K under 50:00",
    kind: "reach",
    reads: "best_time",
    direction: "at_most",
    threshold: "3000",
    distance_m: "10000",
    first_system: { id: crypto.randomUUID(), title: "Run faster" },
  });
  const session = (days: number, lb: number) =>
    api(page, "post", "/api/training-sessions", {
      id: crypto.randomUUID(),
      local_date: isoIn(days),
      activity_type: "strength",
      sets: [{ exercise_id: squat, reps: 5, load: { value: String(lb), unit: "lb" } }],
    });
  // Before the goal started: 245 × 5, heavier than anything since.
  await session(START - 9, 245);
  for (const [days, lb] of [
    [-19, 215],
    [-15, 220],
    [-11, 225],
    [-7, 230],
    [-3, 235],
  ] as const)
    await session(days, lb);
  return { squatGoal: strength.goal.id as string, tenKGoal: tenK.goal.id as string };
}

const REPLY = [
  "Your **squat** is up *20 lb* in three weeks:",
  "",
  "- 215 lb at the start",
  "- 235 lb on your last session",
  "",
  "| Week | Best |",
  "| --- | ---: |",
  "| 1 | 220 lb |",
  "| 3 | 235 lb |",
  "",
  "<script>alert(1)</script> [Open Season](/season) · [bad](javascript:alert(1))",
].join("\\n");

/**
 * Send a Turn through the API, as Tell Koach does. The seeded strength
 * sessions start suggestion runs, and a Turn sent while one runs is
 * `409 reply_running` and runs nothing, so the same Turn is sent again.
 */
async function send(page: Page, text: string, conversation_id: string) {
  const turn = { id: crypto.randomUUID(), text, conversation_id };
  for (let tries = 0; ; tries++) {
    const response = await page.request.post("/api/conversation/turns", {
      data: turn,
      headers: { Origin: new URL(page.url()).origin, Accept: "text/event-stream" },
    });
    if (response.status() !== 409 || tries > 40) {
      expect(response.ok(), await response.text()).toBe(true);
      expect(await response.text()).toMatch(/"type": ?"done"/);
      return;
    }
    await page.waitForTimeout(500);
  }
}

test("a reply renders Markdown safely and shows the chart it asked for", async ({ browser }) => {
  const page = await freshUser(browser);
  const { squatGoal, tenKGoal } = await seed(page);
  const squat = await (
    await page.request.get("/api/series", { params: { kind: "goal", goal_id: squatGoal } })
  ).json();
  // From the goal's start: five points, without the earlier 245.
  expect(squat.points).toHaveLength(5);

  const calls = (args: object) => `[stub-calls] ${JSON.stringify([{ tool: "show_chart", args }])}`;
  const chat = crypto.randomUUID();
  await send(
    page,
    `Chart my squat\n${calls({ kind: "goal", goal_id: squatGoal })}\n[stub-reply] ${REPLY}`,
    chat,
  );
  await send(
    page,
    `And my 10K?\n${calls({ kind: "goal", goal_id: tenKGoal })}\n[stub-reply] No 10 km run since it started.`,
    chat,
  );

  // Tell Koach resumes the chat: its saved Turns, drawn as they were shown.
  await page.locator(".tell-koach-dock button[aria-haspopup=dialog]").click();
  const sheet = page.getByRole("dialog", { name: "Koach" });
  await expect(sheet.locator("#conversation-title")).toHaveText("Chart my squat");
  const reply = sheet.locator("li[data-turn=agent]").first();
  await expect(reply.locator(".md table")).toBeVisible();

  // The Markdown: a list, a table, bold, italic, a screen link; HTML and
  // javascript: stay text.
  const md = reply.locator(".md");
  await expect(md.locator("li")).toHaveText(["215 lb at the start", "235 lb on your last session"]);
  await expect(md.locator("strong").first()).toHaveText("squat");
  await expect(md.locator("em")).toHaveText("20 lb");
  await expect(md.locator("tbody tr")).toHaveCount(2);
  await expect(md.locator("script")).toHaveCount(0);
  await expect(md).toContainText("<script>alert(1)</script>");
  await expect(md).toContainText("[bad](javascript:alert(1))");
  await expect(md.getByRole("link")).toHaveText(["Open Season"]);
  await expect(md.getByRole("link", { name: "Open Season" })).toHaveAttribute("href", "/season");

  // The chart card: the log's series, drawn with the app's Chart.
  const card = reply.getByRole("region", { name: "Chart: Squat 275 × 5" });
  await expect(card).toBeVisible();
  await expect(card.locator("[data-testid=point]")).toHaveCount(5);
  await expect(card.locator("[data-testid=threshold]")).toHaveCount(1);
  await expect(card.getByText(/best 235 lb on .*Goal 275 lb\./)).toBeVisible();
  // One quiet tool step folded away: no "Show chart" row.
  await expect(reply.getByText("Show chart")).toHaveCount(0);
  await card.scrollIntoViewIfNeeded();
  await shot(page, "chart");

  // An empty series reads "No readings since …", never a zero line.
  const empty = sheet
    .locator("li[data-turn=agent]")
    .last()
    .getByRole("region", { name: "Chart: 10K under 50:00" });
  await expect(empty.getByText(/^No readings since/).first()).toBeVisible();
  await expect(empty.locator("[data-testid=point]")).toHaveCount(0);
  await empty.scrollIntoViewIfNeeded();
  await shot(page, "empty");

  // The log follows its end, and only the person's own scroll stops that.
  const log = sheet.locator("div.overflow-y-auto:has(> ol)");
  const fromEnd = () => log.evaluate((el) => el.scrollHeight - el.clientHeight - el.scrollTop);
  await expect.poll(fromEnd).toBeLessThan(2);
  await log.hover();
  await page.mouse.wheel(0, -400);
  await page.waitForTimeout(1200);
  expect(await fromEnd()).toBeGreaterThan(200);
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await page.close();
});
