import { type Browser, type Locator, type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";
import { openSystem } from "./season";

// Progression rules on screen (T56, TRN-9, SEA-9, UI-7, UI-8), with synthetic
// data only (constitution 5.6): a system's rule under its title on Season, rules
// by activity type in You, and an exercise's rule in a workout template. Each
// project has its own User; the tests share it, so they run in order.

test.describe.configure({ mode: "serial" });

const zone = "America/New_York";
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());

type RuleOut = {
  id: string;
  text: string;
  scope: {
    kind: string;
    activity_type: string | null;
    system_id: string | null;
    workout_exercise_id: string | null;
  };
};

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

async function freshUser(browser: Browser): Promise<Page> {
  const user = `rules-${test.info().project.name}`;
  const first = await newPage(browser);
  await signInAs(first, user);
  await landsOnToday(first);
  const erased = await first.request.post("/api/delete-all-my-data", {
    headers: { Origin: new URL(first.url()).origin },
  });
  expect(erased.ok()).toBe(true);
  await first.close();
  const page = await newPage(browser);
  await signInAs(page, user);
  await landsOnToday(page);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  return page;
}

async function api(page: Page, method: "post" | "patch" | "put", path: string, data: object) {
  const origin = new URL(page.url()).origin;
  const response = await page.request[method](path, { data, headers: { Origin: origin } });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

async function rules(page: Page): Promise<RuleOut[]> {
  return (await (await page.request.get("/api/progression-rules")).json()).rules;
}

async function exerciseId(page: Page, name: string): Promise<string> {
  const { exercises } = await (await page.request.get("/api/exercises")).json();
  const found = exercises.find((x: { name: string }) => x.name === name);
  expect(found, name).toBeTruthy();
  return found.id;
}

// Centred on what the state is about, so the Tell Koach dock never hides it.
async function shot(page: Page, name: string, locator: Locator) {
  await page.evaluate(() => document.fonts.ready);
  await locator.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

test("a system's rule reads under its title on Season, and clearing it removes it", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  const season = await api(page, "post", "/api/seasons", {
    id: crypto.randomUUID(),
    name: "Winter strength",
    starts_on: today,
    current: true,
  });
  const goal = await api(page, "post", "/api/goals", {
    id: crypto.randomUUID(),
    season_id: season.id,
    title: "Bench 225 lb for 5",
    started_on: today,
    kind: "reach",
    reads: "personal_record",
    direction: "at_least",
    threshold: "225",
    load_unit: "lb",
    exercise_id: await exerciseId(page, "Bench press"),
    reps: 5,
    first_system: { id: crypto.randomUUID(), title: "Lift twice a week" },
  });
  await api(page, "patch", `/api/systems/${goal.system.id}`, {
    when_where: "Mon and Thu at 7, before work",
  });

  await page.goto("/season");
  const system = await openSystem(page, "Lift twice a week");
  await expect(system.getByText(/^Mon and Thu at 7, before work/)).toBeVisible();
  await expect(system.getByText(/^Progression:/)).toHaveCount(0);

  await system.getByRole("button", { name: /^Edit system: Lift twice a week/ }).click();
  const sheet = page.getByRole("dialog", { name: "Edit system" });
  await sheet
    .getByLabel("Progression rule (optional)")
    .fill("Add 5 lb a week; hold bench if a set falls short twice");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();
  await expect(
    system.getByText("Progression: Add 5 lb a week; hold bench if a set falls short twice"),
  ).toBeVisible();
  const set = await rules(page);
  expect(set).toHaveLength(1);
  expect(set[0].scope).toMatchObject({ kind: "system", system_id: goal.system.id });
  await shot(page, "rules-season-system", system);

  // It reads back in the sheet; a save that changes only the title keeps it.
  await system.getByRole("button", { name: /^Edit system: Lift twice a week/ }).click();
  await expect(sheet.getByLabel("Progression rule (optional)")).toHaveValue(
    "Add 5 lb a week; hold bench if a set falls short twice",
  );
  await sheet.getByLabel("System").fill("Lift twice a week, heavy");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();
  const renamed = page.getByRole("listitem", { name: "Lift twice a week, heavy" });
  await expect(renamed.getByText(/^Progression: Add 5 lb a week/)).toBeVisible();
  expect((await rules(page))[0].id).toBe(set[0].id);

  // Clearing the words removes the rule.
  await renamed.getByRole("button", { name: /^Edit system/ }).click();
  await sheet.getByLabel("Progression rule (optional)").fill("");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();
  await expect(renamed.getByText(/^Progression:/)).toHaveCount(0);
  expect(await rules(page)).toEqual([]);
  await page.close();
});

test("You lists rules by activity type, adds, edits and removes one", async ({ browser }) => {
  const page = await freshUser(browser);
  await page.goto("/you");
  await expect(page.getByRole("link", { name: /Progression rules/ })).toContainText("None yet");
  await page.getByRole("link", { name: /Progression rules/ }).click();
  const section = page.getByRole("region", { name: "Progression rules" });
  await expect(section.getByText(/None yet/)).toBeVisible();

  await section.getByRole("button", { name: "Add rule" }).click();
  const add = page.getByRole("dialog", { name: "Add progression rule" });
  // Blank words are refused before anything is sent.
  await add.getByRole("button", { name: "Save" }).click();
  await expect(add.getByRole("alert")).toHaveText("Write the rule in your own words.");
  await add.getByLabel("Activity").selectOption({ label: "Strength" });
  await add.getByLabel("Rule").fill("Add 5 lb when every working set hits its reps");
  await add.getByRole("button", { name: "Save" }).click();
  await expect(add).toBeHidden();

  // Strength is taken, so the next one offers the rest.
  await section.getByRole("button", { name: "Add rule" }).click();
  await expect(add.getByLabel("Activity").locator("option")).not.toContainText(["Strength"]);
  await add.getByLabel("Activity").selectOption({ label: "Run" });
  await add
    .getByLabel("Rule")
    .fill("Add 5 minutes to the long run each week; every fourth week, drop back by a third");
  await add.getByRole("button", { name: "Save" }).click();
  await expect(add).toBeHidden();

  const list = section.getByRole("list", { name: "Rules by activity" });
  await expect(list.getByRole("listitem")).toHaveCount(2);
  await expect(list.getByRole("button", { name: /Strength/ })).toContainText(
    "Add 5 lb when every working set hits its reps",
  );
  const set = await rules(page);
  expect(set.map((r) => r.scope.activity_type).sort()).toEqual(["run", "strength"]);
  await shot(page, "rules-you", section);
  await page.goBack();
  await expect(page.getByRole("link", { name: /Progression rules/ })).toContainText("2 rules");
  await page.getByRole("link", { name: /Progression rules/ }).click();

  // Edit keeps the rule's ID; Remove takes it out.
  await list.getByRole("button", { name: /Strength/ }).click();
  const edit = page.getByRole("dialog", { name: "Strength rule" });
  await expect(edit.getByLabel("Rule")).toHaveValue(
    "Add 5 lb when every working set hits its reps",
  );
  await edit.getByLabel("Rule").fill("Add 5 lb when every working set hits 5 reps");
  await edit.getByRole("button", { name: "Save" }).click();
  await expect(edit).toBeHidden();
  await expect(list.getByRole("button", { name: /Strength/ })).toContainText("hits 5 reps");
  const strength = set.find((r) => r.scope.activity_type === "strength");
  expect((await rules(page)).find((r) => r.scope.activity_type === "strength")?.id).toBe(
    strength?.id,
  );

  await list.getByRole("button", { name: /Run/ }).click();
  await page
    .getByRole("dialog", { name: "Run rule" })
    .getByRole("button", { name: "Remove" })
    .click();
  await expect(list.getByRole("listitem")).toHaveCount(1);
  expect((await rules(page)).map((r) => r.scope.activity_type)).toEqual(["strength"]);
  await page.close();
});

test("an exercise's rule in a workout follows it when the workout is saved", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  const bench = await exerciseId(page, "Bench press");
  const row = await exerciseId(page, "Barbell row");
  const fives = [1, 2, 3].map(() => ({
    set_type: "working",
    amrap: false,
    reps_min: 5,
    reps_max: 5,
  }));
  const upperA = await api(page, "post", "/api/templates", {
    id: crypto.randomUUID(),
    name: "Upper A",
    activity_type: "strength",
    exercises: [
      { exercise_id: bench, sets: fives },
      { exercise_id: row, sets: fives },
    ],
  });

  await page.goto("/week");
  await page
    .getByRole("region", { name: "Training setup" })
    .getByRole("button", { name: "Workouts" })
    .click();
  await page
    .getByRole("dialog", { name: "Your workouts" })
    .getByRole("button", { name: /Upper A/ })
    .click();
  const sheet = page.getByRole("dialog", { name: "Upper A" });
  const benchRule = sheet.getByLabel("Progression rule for Bench press (optional)");
  await expect(benchRule).toHaveValue("");
  await benchRule.fill("Add 2.5 kg when all sets hit 5");
  await shot(page, "rules-template-exercise", benchRule);
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();

  let set = await rules(page);
  expect(set).toHaveLength(1);
  expect(set[0]).toMatchObject({
    text: "Add 2.5 kg when all sets hit 5",
    scope: { kind: "template_exercise" },
  });
  const saved = await (await page.request.get(`/api/templates/${upperA.id}`)).json();
  expect(set[0].scope.workout_exercise_id).toBe(saved.exercises[0].id);

  // Saving again replaces the list: the rule follows bench to its new row and
  // row gains its own. A second bench row holds a rule of its own too.
  const workouts = page.getByRole("dialog", { name: "Your workouts" });
  await workouts.getByRole("button", { name: /Upper A/ }).click();
  await expect(benchRule).toHaveValue("Add 2.5 kg when all sets hit 5");
  await sheet.getByRole("button", { name: "Add a set of Bench press" }).click();
  await sheet.getByLabel("Progression rule for Barbell row (optional)").fill("Add 5 lb");
  await sheet.getByRole("button", { name: "Add exercise" }).click();
  await sheet.getByLabel("Exercise 3").selectOption({ label: "Bench press" });
  await sheet.getByLabel("Bench press set 1 reps").nth(1).fill("8");
  await sheet
    .getByLabel("Progression rule for Bench press (optional)")
    .nth(1)
    .fill("Back-off set: keep the load, add a rep a week");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();
  const resaved = await (await page.request.get(`/api/templates/${upperA.id}`)).json();
  set = await rules(page);
  const on = (id: string) => set.find((r) => r.scope.workout_exercise_id === id)?.text;
  expect(resaved.exercises.map((x: { exercise_id: string }) => x.exercise_id)).toEqual([
    bench,
    row,
    bench,
  ]);
  expect(resaved.exercises[0].id).not.toBe(saved.exercises[0].id);
  expect(on(resaved.exercises[0].id)).toBe("Add 2.5 kg when all sets hit 5");
  expect(on(resaved.exercises[1].id)).toBe("Add 5 lb");
  expect(on(resaved.exercises[2].id)).toBe("Back-off set: keep the load, add a rep a week");
  expect(set).toHaveLength(3);

  // Clearing the first bench row's words removes only its rule.
  await workouts.getByRole("button", { name: /Upper A/ }).click();
  await expect(benchRule.nth(1)).toHaveValue("Back-off set: keep the load, add a rep a week");
  await benchRule.first().fill("");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();
  expect((await rules(page)).map((r) => r.text).sort()).toEqual([
    "Add 5 lb",
    "Back-off set: keep the load, add a rep a week",
  ]);
  await page.close();
});
