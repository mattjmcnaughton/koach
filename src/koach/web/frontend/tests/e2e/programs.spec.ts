import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// Programs on screen (T49, PROP-1, PROP-2, UI-3, UI-5), from a program created
// through the API, with synthetic data only. The program starts next Monday,
// so any day works: a 4-week "Strength block" with Upper A on Monday and Lower
// A on Thursday plans 8 workouts (TDD R2 5.5's worked example).

const zone = "America/New_York";
const DAY = 86_400_000;
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);
const nextMonday = plus(today, 7 - ((new Date(`${today}T00:00:00Z`).getUTCDay() + 6) % 7));
const long = (iso: string) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    weekday: "long",
    month: "short",
    day: "numeric",
  });

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

// Each run starts its synthetic User from nothing, as plans.spec.ts does.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `programs-${test.info().project.name}`;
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
  const origin = new URL(page.url()).origin;
  const response = await page.request[method](path, { data, headers: { Origin: origin } });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

async function seed(page: Page) {
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const found = await page.request.get("/api/exercises");
  const library = new Map<string, string>(
    (await found.json()).exercises.map((e: { name: string; id: string }) => [e.name, e.id]),
  );
  // The squat's training max, from before the program: 75% reads 160 lb.
  await api(
    page,
    "put",
    `/api/exercises/${library.get("Back squat")}/training-maxes/${plus(today, -7)}`,
    {
      load: { value: "215", unit: "lb" },
    },
  );
  const fives = (name: string, percent: string) => ({
    exercise_id: library.get(name),
    sets: [1, 2, 3].map(() => ({ reps_min: 5, reps_max: 5, load_percent: percent })),
  });
  const template = (name: string, exercises: object[]) =>
    api(page, "post", "/api/templates", {
      id: crypto.randomUUID(),
      name,
      activity_type: "strength",
      exercises,
    });
  const upper = await template("Upper A", [fives("Bench press", "75")]);
  const lower = await template("Lower A", [fives("Back squat", "75")]);
  await api(page, "post", "/api/programs", {
    id: crypto.randomUUID(),
    name: "Strength block",
    weeks: 4,
    slots: [1, 2, 3, 4].flatMap((week) => [
      { week, weekday: 1, template_id: upper.id },
      { week, weekday: 4, template_id: lower.id },
    ]),
  });
}

test("A program starts from its sheet, marks Week, and changes this and later weeks", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await seed(page);
  await page.getByRole("link", { name: "Week" }).first().click();

  // Week › Training setup › Programs, then the program's weeks and its start.
  await page
    .getByRole("region", { name: "Training setup" })
    .getByRole("button", { name: "Programs" })
    .click();
  const list = page.getByRole("dialog", { name: "Programs" });
  await list.getByRole("button", { name: /^Strength block/ }).click();
  const sheet = page.getByRole("dialog", { name: "Strength block" });
  await expect(sheet.getByRole("listitem").filter({ hasText: "Week 4" })).toContainText(
    "Thu · Lower A",
  );
  await expect(sheet.getByLabel("Start on")).toHaveValue(nextMonday);
  await shot(page, "program-sheet");
  await sheet.getByRole("button", { name: "Start…" }).click();

  // The confirmation lists all 8 workouts, Mon and Thu for 4 weeks.
  const confirm = page.getByRole("dialog", { name: "Start Strength block" });
  const lines = confirm.getByRole("list", { name: "What will change" }).getByRole("listitem");
  await expect(lines).toHaveCount(8);
  await expect(lines.first()).toContainText("Upper A · week 1");
  await expect(lines.last()).toContainText("Lower A · week 4");
  await expect(confirm.getByText("8 workouts to plan")).toBeVisible();
  await shot(page, "program-start");
  await confirm.getByRole("button", { name: "Confirm" }).click();
  await expect(confirm).toBeHidden();

  // Week 1 is next week: two days marked "Strength block · week 1".
  await page.getByRole("button", { name: "Next week" }).click();
  const days = page.getByRole("region", { name: /^Days, / });
  const row = (title: string, date: string) =>
    days.getByRole("button", { name: `${title}, ${long(date)}` });
  await expect(row("Upper A", nextMonday)).toContainText("Strength block · week 1");
  await expect(row("Lower A", plus(nextMonday, 3))).toContainText("Strength block · week 1");
  await expect(days.getByText(/Strength block · week 1/)).toHaveCount(2);
  await shot(page, "program-week");

  // A planned workout reads its percentage of the training max.
  await row("Lower A", plus(nextMonday, 3)).click();
  const lower = page.getByRole("dialog", { name: "Lower A" });
  await expect(lower).toContainText("75% of training max 215 lb ≈ 160 lb");
  await shot(page, "program-percent");
  await lower.getByRole("button", { name: "Close" }).click();
  await expect(lower).toBeHidden();

  // Upper A of week 2, for this and later weeks: weeks 2, 3 and 4.
  await page.getByRole("button", { name: "Next week" }).click();
  await row("Upper A", plus(nextMonday, 7)).click();
  await page
    .getByRole("dialog", { name: "Upper A" })
    .getByRole("button", { name: "Change the plan…" })
    .click();
  const edit = page.getByRole("dialog", { name: "Change the plan" });
  await expect(edit).toContainText("Strength block · week 2");
  await edit.getByRole("button", { name: "Add a set of Bench press" }).click();
  await shot(page, "program-edit");
  await edit.getByRole("button", { name: "This and later weeks…" }).click();
  const later = page.getByRole("dialog", { name: "This and later weeks" });
  const listed = later.getByRole("list", { name: "What will change" }).getByRole("listitem");
  await expect(listed).toHaveCount(3);
  await expect(listed.nth(0)).toContainText("Upper A · week 2");
  await expect(listed.nth(2)).toContainText("Upper A · week 4");
  await expect(later.getByText("3 workouts to change")).toBeVisible();
  await shot(page, "program-later-weeks");

  // Week 3 gains an outcome before Confirm: refused whole, and the list refreshes.
  const plans = await page.request.get(
    `/api/plan-items?from=${plus(nextMonday, 14)}&to=${plus(nextMonday, 14)}`,
  );
  const week3 = (await plans.json()).plan_items[0];
  await api(page, "put", `/api/plan-items/${week3.id}/outcome`, { outcome: "skipped" });
  await later.getByRole("button", { name: "Confirm" }).click();
  await expect(later.getByRole("alert")).toContainText("changed since it was listed");
  await expect(listed).toHaveCount(2);
  await expect(listed.nth(1)).toContainText("Upper A · week 4");
  await later.getByRole("button", { name: "Confirm" }).click();
  await expect(later).toBeHidden();

  // Weeks 2 and 4 have 4 sets now; skipped week 3 kept its 3.
  const read = async (date: string) => {
    const found = await page.request.get(`/api/plan-items?from=${date}&to=${date}`);
    return (await found.json()).plan_items[0].workout.exercises[0].sets.length;
  };
  await expect.poll(() => read(plus(nextMonday, 7))).toBe(4);
  expect(await read(plus(nextMonday, 21))).toBe(4);
  expect(await read(plus(nextMonday, 14))).toBe(3);

  // Week 4 alone, and it gains an outcome before Confirm: the refreshed list is
  // empty, so the sheet says nothing is left to change and offers only Close.
  await page.getByRole("button", { name: "Next week" }).click();
  await page.getByRole("button", { name: "Next week" }).click();
  await row("Upper A", plus(nextMonday, 21)).click();
  await page
    .getByRole("dialog", { name: "Upper A" })
    .getByRole("button", { name: "Change the plan…" })
    .click();
  await page
    .getByRole("dialog", { name: "Change the plan" })
    .getByRole("button", { name: "This and later weeks…" })
    .click();
  await expect(listed).toHaveCount(1);
  const week4 = await page.request.get(
    `/api/plan-items?from=${plus(nextMonday, 21)}&to=${plus(nextMonday, 21)}`,
  );
  await api(page, "put", `/api/plan-items/${(await week4.json()).plan_items[0].id}/outcome`, {
    outcome: "skipped",
  });
  await later.getByRole("button", { name: "Confirm" }).click();
  await expect(later.getByText(/^Nothing left to change/)).toBeVisible();
  await expect(later.getByRole("alert")).toContainText("changed since it was listed");
  await expect(later.getByRole("button", { name: "Confirm" })).toHaveCount(0);
  await expect(later.getByRole("list", { name: "What will change" })).toHaveCount(0);
  await shot(page, "program-later-weeks-empty");
  await later.getByRole("button", { name: "Close" }).click();
  await expect(later).toBeHidden();
  expect(await read(plus(nextMonday, 21))).toBe(4);
  await page.close();
});
