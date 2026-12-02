import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: "America/New_York",
    locale: "en-US",
  });
}

// Seasons are never hard-deleted, so each run starts its synthetic User from
// nothing: Delete all my data, then a first sign-in in a fresh browser.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `season-${test.info().project.name}`;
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
  const units = await page.request.patch("/api/profile", {
    data: { units: "us" },
    headers: { Origin: origin },
  });
  expect(units.ok()).toBe(true);
  return page;
}

// "Add its first habit" sits in an empty system; once a goal has habits,
// "Add habit" sits on the goal and asks which system when it has several.
async function addHabit(
  page: Page,
  where: { goal: string; system: string; first?: boolean; pick?: boolean },
  fill: {
    title: string;
    each?: "Day" | "Week";
    tracks: string;
    activity?: string;
    target?: string;
  },
) {
  const card = page.getByRole("article", { name: where.goal });
  if (where.first) {
    await card
      .getByRole("region", { name: where.system })
      .getByRole("button", { name: "Add its first habit" })
      .click();
  } else {
    await card.getByRole("button", { name: "Add habit", exact: true }).click();
  }
  const sheet = page.getByRole("dialog", { name: "Add habit" });
  if (where.pick) await sheet.getByLabel("System").selectOption({ label: where.system });
  else await expect(sheet.getByLabel("System")).toHaveCount(0);
  await sheet.getByLabel("Habit", { exact: true }).fill(fill.title);
  if (fill.each) await sheet.getByRole("radio", { name: fill.each }).check();
  await sheet.getByLabel("What it tracks").selectOption({ label: fill.tracks });
  if (fill.activity) await sheet.getByLabel("Activity").selectOption({ label: fill.activity });
  if (fill.target) await sheet.getByLabel("Target number").fill(fill.target);
  await sheet.getByRole("button", { name: "Add habit" }).click();
  await expect(sheet).toBeHidden();
}

test("Season: goals with systems and habits, check-ins and other seasons", async ({ browser }) => {
  const page = await freshUser(browser);
  await page.getByRole("link", { name: "Season" }).first().click();
  await expect(page.getByRole("heading", { name: "No current season" })).toBeVisible();
  await shot(page, "season-empty");

  await page.getByRole("button", { name: "Start a season" }).click();
  const start = page.getByRole("dialog", { name: "Start a season" });
  await start.getByLabel("Name").fill("Winter strength");
  await start.getByLabel("Starts").fill("2026-11-02");
  await start.getByLabel("Ends (optional)").fill("2027-03-31");
  await start.getByRole("button", { name: "Start season" }).click();
  await expect(page.getByRole("heading", { name: "Winter strength" })).toBeVisible();

  // A keep goal on body weight, entered in lb and read back in lb.
  await page.getByRole("button", { name: "Add goal" }).click();
  const goal = page.getByRole("dialog", { name: "Add goal" });
  await goal.getByRole("radio", { name: "State" }).check();
  await goal.getByLabel("The result, in your words").fill("Body weight 165 to 172 lb");
  await goal.getByRole("radio", { name: "Body weight" }).check();
  await goal.getByRole("radio", { name: "Between" }).check();
  await goal.getByLabel("From (lb)").fill("165");
  await goal.getByLabel("To (lb)").fill("172");
  await goal.getByLabel("Who you're becoming (optional)").fill("someone steady");
  await goal.getByLabel("First system: how you'll pursue it").fill("Weekday eating");
  await goal.getByLabel("When and where (optional)").fill("Mon to Fri, packed lunch");
  await shot(page, "season-add-goal");
  await goal.getByRole("button", { name: "Add goal" }).click();
  await expect(goal).toBeHidden();
  const steady = page.getByRole("article", { name: "Body weight 165 to 172 lb" });
  await expect(steady.getByText("Body weight between 165 and 172 lb")).toBeVisible();
  await expect(steady.getByText("State", { exact: true })).toBeVisible();

  // A reach goal on values the person records, in minutes.
  await page.getByRole("button", { name: "Add goal" }).click();
  await goal.getByLabel("The result, in your words").fill("5 km in under 25 minutes");
  await goal.getByLabel("Unit", { exact: true }).fill("min");
  await goal.getByRole("radio", { name: "At most" }).check();
  await goal.getByLabel("Number (min)").fill("25");
  await goal.getByLabel("Reach it by (optional)").fill("2027-01-31");
  await goal.getByLabel("First system: how you'll pursue it").fill("Run three times a week");
  await goal.getByRole("button", { name: "Add goal" }).click();
  await expect(goal).toBeHidden();
  const run = page.getByRole("article", { name: "5 km in under 25 minutes" });
  await expect(run.getByText(/^Achievement · counts from .+ · by Jan 31$/)).toBeVisible();

  const eating = { goal: "Body weight 165 to 172 lb", system: "Weekday eating" };
  await addHabit(
    page,
    { ...eating, first: true },
    { title: "8,000 steps", tracks: "Steps", target: "8000" },
  );
  await addHabit(page, eating, {
    title: "Alcohol-free",
    tracks: "Yes or no (a check-in)",
  });
  await addHabit(
    page,
    { goal: "5 km in under 25 minutes", system: "Run three times a week", first: true },
    {
      title: "Runs",
      each: "Week",
      tracks: "Training sessions",
      activity: "Run",
      target: "3",
    },
  );
  await expect(page.getByText("At least 8,000 steps a day")).toBeVisible();
  await expect(page.getByText("At least 3 runs a week")).toBeVisible();

  // With a second system, the goal's Add habit asks which one (UI-7).
  await steady.getByRole("button", { name: "Add system" }).click();
  const added = page.getByRole("dialog", { name: "Add system" });
  await added.getByLabel("System", { exact: true }).fill("Weekend walks");
  await added.getByRole("button", { name: "Add system" }).click();
  await expect(added).toBeHidden();
  await addHabit(
    page,
    { ...eating, system: "Weekend walks", pick: true },
    {
      title: "Long walk",
      each: "Week",
      tracks: "Training sessions",
      activity: "Walk",
      target: "1",
    },
  );
  await expect(
    steady.getByRole("region", { name: "Weekend walks" }).getByText("Long walk"),
  ).toBeVisible();
  await expect(
    steady.getByRole("region", { name: "Weekday eating" }).getByText("Long walk"),
  ).toHaveCount(0);

  // A check-in answered Yes, then pressed again: unanswered, never No (SEA-5).
  const answer = page.getByRole("group", { name: "Alcohol-free, today" });
  await answer.getByRole("button", { name: "Yes" }).click();
  await expect(answer.getByRole("button", { name: "Yes" })).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  await expect(answer.getByRole("button", { name: "Yes" })).toHaveAttribute("aria-pressed", "true");
  await shot(page, "season-goals");
  await answer.getByRole("button", { name: "Yes" }).click();
  await expect(answer.getByRole("button", { name: "Yes" })).toHaveAttribute(
    "aria-pressed",
    "false",
  );
  await expect(answer.getByRole("button", { name: "No" })).toHaveAttribute("aria-pressed", "false");

  // A new target from today.
  await page.getByRole("button", { name: /^8,000 steps/ }).click();
  const habit = page.getByRole("dialog", { name: "Edit habit" });
  await habit.getByLabel("Target number").fill("9000");
  await habit.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("At least 9,000 steps a day")).toBeVisible();

  // A goal's last system can't be removed on its own; Koach says why.
  await run.getByRole("button", { name: "Edit system: Run three times a week" }).click();
  const system = page.getByRole("dialog", { name: "Edit system" });
  await system.getByRole("button", { name: "Remove system" }).click();
  const confirm = page.getByRole("dialog", { name: "Remove this system?" });
  await confirm.getByRole("button", { name: "Remove system" }).click();
  await expect(confirm.getByRole("alert")).toHaveText(/at least one system/);
  await shot(page, "season-last-system");
  await confirm.getByRole("button", { name: "Cancel" }).click();
  await system.getByRole("button", { name: "Cancel" }).click();

  // The goal's fixed fields are read-only when editing it.
  await run.getByRole("button", { name: "Edit goal 5 km in under 25 minutes" }).click();
  const edit = page.getByRole("dialog", { name: "Edit goal" });
  await expect(edit.getByText("To change these, remove the goal and add another.")).toBeVisible();
  await shot(page, "season-edit-goal");
  await edit.getByRole("button", { name: "Remove goal" }).click();
  await page
    .getByRole("dialog", { name: "Remove this goal?" })
    .getByRole("button", { name: "Remove goal" })
    .click();
  await expect(run).toHaveCount(0);

  // Another season becomes current; switching back shows winter's goals again.
  await page.getByRole("button", { name: "Start a new season" }).click();
  await start.getByLabel("Name").fill("Spring running");
  await start.getByLabel("Starts").fill("2027-04-01");
  await start.getByRole("button", { name: "Start season" }).click();
  await expect(page.getByRole("heading", { name: "Spring running" })).toBeVisible();
  await expect(steady).toHaveCount(0);
  const others = page.getByRole("region", { name: "Other seasons" });
  await expect(others.getByText("Winter strength")).toBeVisible();
  await others.scrollIntoViewIfNeeded();
  await shot(page, "season-other-seasons");
  await others.getByRole("button", { name: "Make Winter strength current" }).click();
  await expect(page.getByRole("heading", { name: "Winter strength" })).toBeVisible();
  await expect(steady).toBeVisible();
  await page.close();
});

// T24's proof: each goal state that differs in colour (TDD 7.2, design.md
// States), the Add goal sheet with each reading, Add value, a keep goal's
// weekly marks and a habit's recent record, all from synthetic data recorded
// through the API. Season reads a fixed set of endpoints, never one per goal
// or habit (the Accanto lesson; the query counts are in test_season_reads.py).
const zone = "America/New_York";
// Calendar arithmetic on today's date in New York, so a daylight-saving
// change between then and now never shifts the day.
const isoIn = (days: number) => {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
  const day = new Date(`${today}T12:00:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
};
const short = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric" });

async function api(page: Page, method: "post" | "patch", path: string, data: object) {
  const origin = new URL(page.url()).origin;
  const response = await page.request[method](path, { data, headers: { Origin: origin } });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

test("Season: every goal state, each reading, weekly marks and the recent record", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { units: "metric", time_zone: zone });
  const started = isoIn(-63);
  const season = await api(page, "post", "/api/seasons", {
    id: crypto.randomUUID(),
    name: "Winter strength",
    starts_on: isoIn(-70),
    current: true,
  });
  const goal = (fields: object) =>
    api(page, "post", "/api/goals", {
      id: crypto.randomUUID(),
      season_id: season.id,
      started_on: started,
      first_system: { id: crypto.randomUUID(), title: "Steady weeks", when_where: "Every morning" },
      ...fields,
    });
  const keep = (title: string, unit: string, threshold: string, end?: string) =>
    goal({
      title,
      kind: "keep",
      reads: "goal_values",
      unit,
      direction: "at_most",
      threshold,
      end_date: end ?? null,
    });
  const value = (goalId: string, days: number, v: string) =>
    api(page, "post", "/api/goal-values", {
      id: crypto.randomUUID(),
      goal_id: goalId,
      on_date: isoIn(days),
      value: v,
    });

  const fiveK = await goal({
    title: "5 km in 25 minutes",
    identity: "someone who runs",
    kind: "reach",
    reads: "goal_values",
    unit: "min",
    direction: "at_most",
    threshold: "25",
  });
  await value(fiveK.goal.id, -20, "26.5");
  await value(fiveK.goal.id, -6, "25.4");
  const weight = await goal({
    title: "Body weight 75 to 78 kg",
    kind: "keep",
    reads: "body_weight",
    direction: "between",
    threshold: "75",
    threshold_high: "78",
    load_unit: "kg",
  });
  for (const [days, kg] of [
    [-24, "76.8"],
    [-10, "78.6"],
    // Today, so the latest weigh-in is in this week whatever the weekday.
    [0, "77.4"],
  ] as const) {
    await api(page, "post", "/api/measurements", {
      id: crypto.randomUUID(),
      kind: "body_weight",
      local_date: isoIn(days),
      value: { value: kg, unit: "kg" },
    });
  }
  const heart = await keep("Resting heart rate at most 58 bpm", "bpm", "58");
  await value(heart.goal.id, -8, "57");
  await value(heart.goal.id, -1, "61");
  const waist = await keep("Waist at most 86 cm", "cm", "86", isoIn(-10));
  await value(waist.goal.id, -50, "85.5");
  await value(waist.goal.id, -30, "85");
  await keep("Sleep score at most 10", "points", "10");

  // A habit whose recent record has every mark: reached, recorded but not
  // reached, and not recorded.
  await api(page, "post", "/api/habits", {
    id: crypto.randomUUID(),
    system_id: weight.system.id,
    title: "Daily steps",
    started_on: started,
    period: "day",
    measure: "amount",
    matcher: "measurement",
    measurement_kind: "steps",
    target: { value: "8000", direction: "at_least" },
  });
  for (const [days, steps] of [
    [-1, "9000"],
    [-2, "5000"],
    [-4, "8800"],
  ] as const) {
    await api(page, "post", "/api/measurements", {
      id: crypto.randomUUID(),
      kind: "steps",
      local_date: isoIn(days),
      value: { value: steps, unit: "count" },
    });
  }

  // Requests per screen: one read of each, however many goals and habits.
  const reads: string[] = [];
  let inFlight = 0;
  const isApi = (url: string) => new URL(url).pathname.startsWith("/api/");
  page.on("request", (r) => {
    if (!isApi(r.url())) return;
    inFlight += 1;
    reads.push(`${r.method()} ${new URL(r.url()).pathname}`);
  });
  const settled = (r: { url: () => string }) => {
    if (isApi(r.url())) inFlight -= 1;
  };
  page.on("requestfinished", settled);
  page.on("requestfailed", settled);
  const quiet = async () => {
    let last = -1;
    await expect(() => {
      const still = inFlight === 0 && reads.length === last;
      last = reads.length;
      expect(still).toBe(true);
    }).toPass({ intervals: [400] });
  };

  await page.getByRole("link", { name: "Season" }).first().click();
  const card = (title: string) => page.getByRole("article", { name: title });
  await expect(card("5 km in 25 minutes")).toContainText("Not yet · best 25.4 min");
  await quiet();
  const seasonReads = [
    "GET /api/goal-status",
    "GET /api/profile",
    "GET /api/progress",
    "GET /api/progression-rules",
    "GET /api/seasons",
    "GET /api/seasons/current",
  ];
  expect([...reads].sort()).toEqual(seasonReads);

  // A personal-record goal, added in the sheet; the sheet shows each reading.
  await page.getByRole("button", { name: "Add goal" }).click();
  const sheet = page.getByRole("dialog", { name: "Add goal" });
  await sheet.getByLabel("The result, in your words").fill("Deadlift 140 kg for 3");
  await expect(sheet.getByLabel("Unit", { exact: true })).toBeVisible();
  await shot(page, "season-add-goal-values");
  await sheet.getByRole("radio", { name: "Body weight" }).check();
  await expect(sheet.getByLabel("Number (kg)")).toBeVisible();
  await shot(page, "season-add-goal-body-weight");
  await sheet.getByRole("radio", { name: "Personal record" }).check();
  await sheet.getByLabel("Exercise").selectOption({ label: "Deadlift" });
  await sheet.getByLabel("Reps, at least").fill("3");
  await sheet.getByLabel("Load, at least (kg)").fill("140");
  await sheet.getByLabel("First system: how you'll pursue it").fill("Lift three times a week");
  await shot(page, "season-add-goal-record");
  // A keep goal never reads a personal record.
  await sheet.getByRole("radio", { name: "State" }).check();
  await expect(sheet.getByRole("radio", { name: "Personal record" })).toHaveCount(0);
  await sheet.getByRole("radio", { name: "Achievement" }).check();
  await sheet.getByRole("radio", { name: "Personal record" }).check();
  await sheet.getByLabel("Reps, at least").fill("3");
  await sheet.getByLabel("Load, at least (kg)").fill("140");
  await sheet.getByRole("button", { name: "Add goal" }).click();
  await expect(sheet).toBeHidden();
  const lift = card("Deadlift 140 kg for 3");
  await expect(lift).toContainText("Deadlift: 3 reps or more at 140 kg or more");
  await expect(lift).toContainText("Not yet · no sets");

  const exercises = await (await page.request.get("/api/exercises")).json();
  const deadlift = exercises.exercises.find((e: { name: string }) => e.name === "Deadlift").id;
  const set = (kg: string, set_type = "working") => ({
    exercise_id: deadlift,
    set_type,
    reps: 3,
    load: { value: kg, unit: "kg" },
  });
  await api(page, "post", "/api/training-sessions", {
    id: crypto.randomUUID(),
    local_date: isoIn(0),
    activity_type: "strength",
    sets: [set("150", "warm_up"), set("140")],
  });

  // With a personal-record goal on the screen, the library is read once more.
  reads.length = 0;
  await page.reload();
  await expect(lift).toContainText(`Reached ${short(isoIn(0))}`);
  await quiet();
  // A reload also runs the shell's sign-in check, which is not Season's.
  expect(reads.filter((r) => r !== "GET /api/auth/me").sort()).toEqual(
    [...seasonReads, "GET /api/exercises"].sort(),
  );

  // Each state that differs in colour, in its words (design.md, States).
  const states: [string, RegExp, string][] = [
    ["5 km in 25 minutes", /^Not yet · best 25\.4 min$/, "text-ink"],
    ["Deadlift 140 kg for 3", /^Reached /, "text-pine-strong"],
    [
      "Body weight 75 to 78 kg",
      new RegExp(`^Holding · 77\\.4 kg on ${short(isoIn(0))}$`),
      "text-pine-strong",
    ],
    [
      "Resting heart rate at most 58 bpm",
      new RegExp(`^Slipped · 61 bpm on ${short(isoIn(-1))}$`),
      "text-honey",
    ],
    ["Waist at most 86 cm", /^Kept · \d+ of \d+ weeks recorded$/, "text-pine-strong"],
    ["Sleep score at most 10", /^Not known$/, "text-faint"],
  ];
  for (const [title, line, tone] of states) {
    const status = card(title).getByText(line);
    await expect(status).toBeVisible();
    await expect(status).toHaveClass(new RegExp(tone));
    await card(title).screenshot({
      path: test
        .info()
        .outputPath(`${test.info().project.name}-season-goal-${tone}-${title.split(" ")[0]}.png`),
    });
  }
  // Nothing a person did is red.
  await expect(page.locator("article .text-danger")).toHaveCount(0);

  // A keep goal's weekly marks: while its window runs, and once it is over.
  await expect(
    card("Body weight 75 to 78 kg").getByRole("img", { name: /^Last \d weeks: / }),
  ).toHaveAttribute("aria-label", /^Last \d weeks: .*week of .+ slipped.*held$/);
  await expect(card("Waist at most 86 cm").getByRole("img")).toHaveAttribute(
    "aria-label",
    /^Its last \d weeks: /,
  );
  await expect(page.getByRole("list", { name: "Key to the marks" })).toContainText(
    "Reached, or a week held",
  );
  // A habit's recent record: one mark per day, in words for screen readers.
  const steps = card("Body weight 75 to 78 kg").getByRole("img", { name: /^Last 7 days: / });
  await expect(steps).toHaveAttribute("aria-label", /reached/);
  await expect(steps).toHaveAttribute("aria-label", /recorded, not reached/);
  await expect(steps).toHaveAttribute("aria-label", /not recorded/);
  await card("Body weight 75 to 78 kg").screenshot({
    path: test.info().outputPath(`${test.info().project.name}-season-weekly-marks-and-record.png`),
  });
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, "season-goal-states");

  // Add value sits only on goals that read values.
  await expect(lift.getByRole("button", { name: /Add value/ })).toHaveCount(0);
  await card("5 km in 25 minutes")
    .getByRole("button", { name: "Add value for 5 km in 25 minutes" })
    .click();
  const add = page.getByRole("dialog", { name: "Add value" });
  await add.getByLabel("Value (min)").fill("24.8");
  await shot(page, "season-add-value");
  await add.getByRole("button", { name: "Save" }).click();
  await expect(add).toHaveCount(0);
  await expect(card("5 km in 25 minutes")).toContainText(`Reached ${short(isoIn(0))}`);
  await page.close();
});

// T54's proof (SEA-10, TDD R2 Q14): three seasons, one current. Other seasons
// list their goals with their status as of the season's end date once it has
// passed, otherwise today; each season holds a value that would read
// differently as of the other day. Making one current from the list changes
// only which is current.
test("Season: other seasons with their goals and status", async ({ browser }) => {
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { units: "metric", time_zone: zone });
  const season = (name: string, starts: number, ends: number | null, current = false) =>
    api(page, "post", "/api/seasons", {
      id: crypto.randomUUID(),
      name,
      starts_on: isoIn(starts),
      ends_on: ends === null ? null : isoIn(ends),
      current,
    });
  const goal = (seasonId: string, starts: number, fields: object) =>
    api(page, "post", "/api/goals", {
      id: crypto.randomUUID(),
      season_id: seasonId,
      started_on: isoIn(starts),
      first_system: { id: crypto.randomUUID(), title: "Run three times a week" },
      ...fields,
    });
  const fiveK = {
    title: "5 km in 25 minutes",
    kind: "reach",
    reads: "goal_values",
    unit: "min",
    direction: "at_most",
    threshold: "25",
  };
  const value = (goalId: string, days: number, v: string) =>
    api(page, "post", "/api/goal-values", {
      id: crypto.randomUUID(),
      goal_id: goalId,
      on_date: isoIn(days),
      value: v,
    });
  const weighIn = (days: number, kg: string) =>
    api(page, "post", "/api/measurements", {
      id: crypto.randomUUID(),
      kind: "body_weight",
      local_date: isoIn(days),
      value: { value: kg, unit: "kg" },
    });

  // Summer ended 90 days ago: 26 min then, 24.5 min since; 77 kg then, 80 kg since.
  const summer = await season("Summer base", -180, -90);
  const summerRun = await goal(summer.id, -180, fiveK);
  await value(summerRun.goal.id, -100, "26");
  await value(summerRun.goal.id, -10, "24.5");
  await goal(summer.id, -180, {
    title: "Body weight 75 to 78 kg",
    kind: "keep",
    reads: "body_weight",
    direction: "between",
    threshold: "75",
    threshold_high: "78",
    load_unit: "kg",
  });
  await weighIn(-95, "77");
  await weighIn(-2, "80");
  // Autumn runs another month, so its goal reads as of today.
  const autumn = await season("Autumn 10 km", -60, 30);
  const autumnRun = await goal(autumn.id, -60, {
    ...fiveK,
    title: "10 km in 55 minutes",
    threshold: "55",
  });
  await value(autumnRun.goal.id, -40, "58");
  await value(autumnRun.goal.id, -3, "54.5");
  const winter = await season("Winter strength", -20, null, true);
  await goal(winter.id, -20, { ...fiveK, title: "5 km in 24 minutes", threshold: "24" });

  await page.getByRole("link", { name: "Season" }).first().click();
  await expect(page.getByRole("heading", { name: "Winter strength", level: 2 })).toBeVisible();
  const others = page.getByRole("region", { name: "Other seasons" });
  const listed = (name: string) => others.getByRole("article", { name });
  await expect(others.getByRole("article")).toHaveCount(2);
  const ended = listed("Summer base");
  await expect(ended).toContainText("5 km in 25 minutes");
  await expect(ended).toContainText("Not yet · best 26 min");
  await expect(ended).toContainText(`Holding · 77 kg on ${short(isoIn(-95))}`);
  await expect(ended).toContainText(`As of ${short(isoIn(-90))}, its last day`);
  const running = listed("Autumn 10 km");
  await expect(running).toContainText(`Reached ${short(isoIn(-3))}`);
  await expect(running).not.toContainText("its last day");
  // The list ends the page; the dock covers its foot until scrolled to the end.
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await shot(page, "season-other-seasons-goals");

  // Making Summer current: Winter joins the list, with its goal as of today.
  await others.getByRole("button", { name: "Make Summer base current" }).click();
  await expect(page.getByRole("heading", { name: "Summer base", level: 2 })).toBeVisible();
  await expect(others.getByRole("article")).toHaveCount(2);
  await expect(listed("Winter strength")).toContainText("5 km in 24 minutes");
  await expect(listed("Autumn 10 km")).toContainText(`Reached ${short(isoIn(-3))}`);
  await expect(listed("Summer base")).toHaveCount(0);
  await page.close();
});
