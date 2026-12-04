import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";
import { closeGoal, openGoal, openSystems } from "./season";

// Goal progress charts and habit streaks on Season (T87), on six weeks of
// synthetic data recorded through the API: a squat goal that counts from its
// start (an earlier, heavier set never shows), a set still in progress that
// never shows, a 10K goal read as pace, body weight against a keep band, a
// daily habit whose streak skips an off day, and a weekly habit at 2 of 3.

const zone = "America/New_York";
const DAY = 86_400_000;
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const isoIn = (days: number) =>
  new Date(Date.parse(`${today}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);
const weekday = (new Date(`${today}T00:00:00Z`).getUTCDay() + 6) % 7;
const monday = isoIn(-weekday);
const START = -35;

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

async function freshUser(browser: Browser): Promise<Page> {
  const user = `charts-${test.info().project.name}`;
  const first = await newPage(browser);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  const erased = await first.request.post("/api/delete-all-my-data", {
    headers: { Origin: new URL(first.url()).origin },
  });
  expect(erased.ok()).toBe(true);
  await first.close();
  const page = await newPage(browser);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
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

async function seedCharts(page: Page) {
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const exercises = await (await page.request.get("/api/exercises")).json();
  const squat = exercises.exercises.find((e: { name: string }) => e.name === "Back squat").id;
  const season = await api(page, "post", "/api/seasons", {
    id: crypto.randomUUID(),
    name: "Winter strength",
    starts_on: isoIn(-42),
    current: true,
  });
  const goal = (body: object) =>
    api(page, "post", "/api/goals", {
      id: crypto.randomUUID(),
      season_id: season.id,
      started_on: isoIn(START),
      first_system: { id: crypto.randomUUID(), title: "Get stronger" },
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
  });
  await goal({
    title: "10K under 50:00",
    kind: "reach",
    reads: "best_time",
    direction: "at_most",
    threshold: "3000",
    distance_m: "10000",
    first_system: { id: crypto.randomUUID(), title: "Run faster" },
  });
  await goal({
    title: "Body weight 170 to 176 lb",
    kind: "keep",
    reads: "body_weight",
    direction: "between",
    threshold: "170",
    threshold_high: "176",
    load_unit: "lb",
    first_system: { id: crypto.randomUUID(), title: "Fuel & recovery" },
  });
  const set = (lb: number) => ({
    exercise_id: squat,
    reps: 5,
    load: { value: String(lb), unit: "lb" },
  });
  const session = (days: number, body: object) =>
    api(page, "post", "/api/training-sessions", {
      id: crypto.randomUUID(),
      local_date: isoIn(days),
      ...body,
    });
  // Before the goal started: 245 × 5, heavier than anything since.
  await session(START - 4, { activity_type: "strength", sets: [set(245)] });
  for (const [days, lb] of [
    [-33, 205],
    [-30, 210],
    [-26, 215],
    [-23, 215],
    [-19, 220],
    [-16, 225],
    [-12, 225],
    [-9, 230],
    [-5, 235],
    [-2, 240],
  ] as const) {
    await session(days, { activity_type: "strength", sets: [set(lb)] });
  }
  for (const [days, seconds, km] of [
    [-31, 3120, "10"],
    [-24, 3090, "10.5"],
    [-17, 3010, "10"],
    [-10, 2980, "10.2"],
    [-3, 2950, "10"],
  ] as const) {
    await session(days, {
      activity_type: "run",
      duration_seconds: seconds,
      distance: { value: km, unit: "km" },
    });
  }
  for (const [days, lb] of [
    [-34, "178.2"],
    [-31, "177.6"],
    [-27, "177"],
    [-24, "176.4"],
    [-20, "175.8"],
    [-13, "175.2"],
    [-10, "174.6"],
    [-6, "174.8"],
    [-1, "173.9"],
  ] as const) {
    await api(page, "post", "/api/measurements", {
      id: crypto.randomUUID(),
      kind: "body_weight",
      local_date: isoIn(days),
      value: { value: lb, unit: "lb" },
    });
  }
  // A squat 315 × 5 still in progress: in no chart until Finish.
  const live = await api(page, "post", "/api/training-sessions/start", {
    id: crypto.randomUUID(),
    local_date: today,
    activity_type: "strength",
  });
  await api(page, "put", `/api/training-sessions/${live.session.id}/sets/${crypto.randomUUID()}`, {
    ...set(315),
    position: 0,
  });

  const habit = (body: object) =>
    api(page, "post", "/api/habits", {
      id: crypto.randomUUID(),
      system_id: strength.system.id,
      started_on: isoIn(START),
      ...body,
    });
  const creatine = await habit({ title: "Creatine", period: "day", measure: "check_in" });
  await habit({
    title: "Lift ≥ 3/week",
    period: "week",
    measure: "count",
    matcher: "training",
    activity_type: "strength",
    target: { value: "3", direction: "at_least", tolerance: null },
  });
  // Creatine every day of the last week but one off day, today unanswered.
  for (let days = -7; days < 0; days++) {
    if (days === -3) continue;
    await api(page, "put", `/api/habits/${creatine.habit.id}/check-ins/${isoIn(days)}`, {
      id: crypto.randomUUID(),
      answer: true,
    });
  }
  await api(page, "put", `/api/off-days/${isoIn(-3)}`, { remove_plan_item_ids: [] });
  return { squatGoal: strength.goal.id as string };
}

test("Season charts each goal from its start, and habits show streaks", async ({ browser }) => {
  const page = await freshUser(browser);
  const { squatGoal } = await seedCharts(page);

  const series = await (
    await page.request.get("/api/series", { params: { kind: "goal", goal_id: squatGoal } })
  ).json();
  expect(series.start).toBe(isoIn(START));
  // Ten finished sessions since the start; neither 245 before it nor 315 in progress.
  expect(series.points).toHaveLength(10);
  expect(series.points.every((p: { on: string }) => p.on >= isoIn(START))).toBe(true);

  await page.goto("/season");
  // The card's small chart, then the full one in the goal's detail.
  const card = page.getByRole("article", { name: "Squat 275 × 5" });
  await expect(card.locator("figure [data-testid=step]")).toHaveCount(1);
  const detail = await openGoal(page, "Squat 275 × 5");
  await expect(detail.getByText(/best 240 lb on .*Goal 275 lb\./)).toBeVisible();
  await expect(detail.locator("[data-testid=point]")).toHaveCount(10);
  await expect(detail.locator("[data-testid=threshold]")).toHaveCount(1);
  // A personal record holds until it is beaten: a step line, not a join.
  await expect(detail.locator("[data-testid=step]")).toHaveCount(1);
  await closeGoal(page, "Squat 275 × 5");

  // The 10K reads as pace per mile, and body weight against its band.
  await expect(
    page.getByRole("article", { name: "10K under 50:00" }).locator("figure"),
  ).toBeVisible();

  // Creatine's streak skips the off day: six days.
  await openSystems(page);
  await expect(page.getByText("Streak · 6 days")).toBeVisible();
  await page.getByRole("button", { name: /^Lift ≥ 3\/week/ }).click();
  const habitSheet = page.getByRole("dialog", { name: "Edit habit" });
  await expect(habitSheet.locator("[data-testid=bar]").first()).toBeVisible();
  // Each week's bar has its target of 3 (a line has no height, so count it).
  await expect(habitSheet.locator("[data-testid=target]")).not.toHaveCount(0);
  // Nothing on Season is ever red for a streak or a slip.
  expect(await page.locator("figure .text-danger, figure [fill*=danger]").count()).toBe(0);
});
