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

async function addHabit(
  page: Page,
  system: string,
  fill: {
    title: string;
    each?: "Day" | "Week";
    tracks: string;
    activity?: string;
    target?: string;
  },
) {
  await page
    .getByRole("region", { name: system })
    .getByRole("button", { name: "Add habit" })
    .click();
  const sheet = page.getByRole("dialog", { name: "Add habit" });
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
  await goal.getByRole("radio", { name: "Keep it within" }).check();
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
  await expect(steady.getByText("Keep goal")).toBeVisible();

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
  await expect(run.getByText("Reach goal · by Jan 31")).toBeVisible();

  await addHabit(page, "Weekday eating", { title: "8,000 steps", tracks: "Steps", target: "8000" });
  await addHabit(page, "Weekday eating", {
    title: "Alcohol-free",
    tracks: "Yes or no (a check-in)",
  });
  await addHabit(page, "Run three times a week", {
    title: "Runs",
    each: "Week",
    tracks: "Training sessions",
    activity: "Run",
    target: "3",
  });
  await expect(page.getByText("At least 8,000 steps a day")).toBeVisible();
  await expect(page.getByText("At least 3 runs a week")).toBeVisible();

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
  await run.getByRole("button", { name: "Run three times a week" }).click();
  const system = page.getByRole("dialog", { name: "Edit system" });
  await system.getByRole("button", { name: "Remove system" }).click();
  const confirm = page.getByRole("dialog", { name: "Remove this system?" });
  await confirm.getByRole("button", { name: "Remove system" }).click();
  await expect(confirm.getByRole("alert")).toHaveText(/at least one system/);
  await shot(page, "season-last-system");
  await confirm.getByRole("button", { name: "Cancel" }).click();
  await system.getByRole("button", { name: "Cancel" }).click();

  // The goal's fixed fields are read-only when editing it.
  await run.getByRole("button", { name: /5 km in under 25 minutes/ }).click();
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
  await page.getByRole("button", { name: "Start another season" }).click();
  await start.getByLabel("Name").fill("Spring running");
  await start.getByLabel("Starts").fill("2027-04-01");
  await start.getByRole("button", { name: "Start season" }).click();
  await expect(page.getByRole("heading", { name: "Spring running" })).toBeVisible();
  await expect(steady).toHaveCount(0);
  const others = page.getByRole("region", { name: "Other seasons" });
  await expect(others.getByText("Winter strength")).toBeVisible();
  await others.scrollIntoViewIfNeeded();
  await shot(page, "season-other-seasons");
  await others.getByRole("button", { name: "Make current" }).click();
  await expect(page.getByRole("heading", { name: "Winter strength" })).toBeVisible();
  await expect(steady).toBeVisible();
  await page.close();
});
