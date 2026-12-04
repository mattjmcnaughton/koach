import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// The weekly review (T77) of last week, a week wholly past, recorded through
// the API with synthetic data only: plan vs done, a set short of the plan, a
// goal nothing served, habit hits that skip an off day, and a session to
// settle in one tap.

const zone = "America/New_York";
const DAY = 86_400_000;

const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);
const monday = plus(plus(today, -((new Date(`${today}T00:00:00Z`).getUTCDay() + 6) % 7)), -7);

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

async function freshUser(browser: Browser): Promise<Page> {
  const user = `review-${test.info().project.name}`;
  const first = await newPage(browser);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  const origin = new URL(first.url()).origin;
  const erased = await first.request.post("/api/delete-all-my-data", {
    headers: { Origin: origin },
  });
  expect(erased.ok()).toBe(true);
  await first.close();
  const page = await newPage(browser);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  return page;
}

async function api(page: Page, method: "post" | "patch" | "put", path: string, data: object) {
  const origin = new URL(page.url()).origin;
  const response = await page.request[method](path, { data, headers: { Origin: origin } });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

async function seed(page: Page) {
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const exercises = await (await page.request.get("/api/exercises")).json();
  const id = (name: string) =>
    exercises.exercises.find((e: { name: string }) => e.name === name).id as string;
  const season = await api(page, "post", "/api/seasons", {
    id: crypto.randomUUID(),
    name: "Winter strength",
    starts_on: plus(monday, -14),
    current: true,
  });
  const goal = (title: string, exercise: string) => ({
    id: crypto.randomUUID(),
    season_id: season.id,
    title,
    started_on: plus(monday, -14),
    kind: "reach",
    reads: "personal_record",
    direction: "at_least",
    threshold: "185",
    load_unit: "lb",
    exercise_id: id(exercise),
    reps: 5,
    first_system: { id: crypto.randomUUID(), title: `Train ${exercise}` },
  });
  const bench = await api(page, "post", "/api/goals", goal("Bench 185 × 5", "Bench press"));
  await api(page, "post", "/api/goals", goal("Squat 275 × 5", "Back squat"));
  const creatine = await api(page, "post", "/api/habits", {
    id: crypto.randomUUID(),
    system_id: bench.system.id,
    title: "Creatine",
    started_on: plus(monday, -14),
    period: "day",
    measure: "check_in",
  });
  const plan = await api(page, "post", "/api/planned-workouts", {
    id: crypto.randomUUID(),
    local_date: monday,
    name: "Upper A",
    activity_type: "strength",
    focus_goal_id: bench.goal.id,
    exercises: [
      {
        exercise_id: id("Bench press"),
        sets: [
          { set_type: "warm_up", reps_min: 8, reps_max: 8, load: { value: "95", unit: "lb" } },
          ...Array(3).fill({ reps_min: 5, reps_max: 5, load: { value: "175", unit: "lb" } }),
        ],
      },
    ],
  });
  // Bench target 4 (the third working set, after a warm-up) came in at 4 reps.
  await api(page, "post", `/api/planned-workouts/${plan.id}/record`, {
    id: crypto.randomUUID(),
    changes: [{ exercise_id: id("Bench press"), set: 4, reps: 4 }],
  });
  await api(page, "post", "/api/planned-workouts", {
    id: crypto.randomUUID(),
    local_date: plus(monday, 1),
    name: "Lower A",
    activity_type: "strength",
  });
  await api(page, "post", "/api/training-sessions", {
    id: crypto.randomUUID(),
    local_date: plus(monday, 2),
    activity_type: "ruck",
  });
  await api(page, "put", `/api/off-days/${plus(monday, 3)}`, { remove_plan_item_ids: [] });
  for (const offset of [0, 2, 4]) {
    await api(page, "put", `/api/habits/${creatine.habit.id}/check-ins/${plus(monday, offset)}`, {
      id: crypto.randomUUID(),
      answer: true,
    });
  }
}

test("last week's review reads plan vs done, misses, goals, habits, and settles in one tap", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await seed(page);
  await page.goto("/week");
  await page.getByRole("button", { name: "Previous week" }).click();
  await page.getByRole("link", { name: "Review this week" }).click();
  await expect(page).toHaveURL(new RegExp(`/week/review\\?week=${monday}$`));
  await expect(page.getByRole("heading", { name: "Weekly review" })).toBeVisible();

  // The lead (A14): one sentence, where partly done counts as done, then the strip.
  await expect(page.getByText("1 of 2 planned sessions done.")).toBeVisible();
  await expect(
    page.getByRole("list", { name: "The week at a glance" }).getByRole("listitem"),
  ).toHaveCount(7);
  const plan = page.getByRole("region", { name: "Plan and done" });
  await expect(plan).toContainText("1 of 2 planned done · 1 partly · 1 not recorded");
  await expect(plan).toContainText("Upper APartly done");
  await expect(plan).toContainText("Lower ANot recorded");
  await expect(plan).toContainText("Off day");
  await expect(page.getByRole("region", { name: "Sets short of the plan" })).toContainText(
    "Bench press set 3: 4 of 5 reps",
  );
  const goals = page.getByRole("region", { name: "Sessions per goal" });
  await expect(goals).toContainText("Bench 185 × 51 session · focus 1");
  await expect(goals).toContainText("No sessions toward these yet");
  await expect(goals).toContainText("Squat 275 × 5");
  // Mon, Wed, Fri reached; Tue, Sat, Sun not recorded; Thu off and skipped.
  await expect(page.getByRole("region", { name: "Habits" })).toContainText("3 of 6 days · 1 off");

  const settle = page.getByRole("region", { name: "Which goal was each one for?" });
  await expect(settle).toContainText("Ruck");
  await settle.getByRole("button", { name: "No goal" }).click();
  // Settled as No goal: it stays listed as such, with goals one tap away.
  await expect(settle).toContainText(/Ruck · \w{3} · No goal/);
  await expect(settle.getByRole("button", { name: "No goal" })).toHaveCount(0);
  await expect(settle.getByRole("button", { name: "Squat 275 × 5" })).toBeVisible();
});
