import { type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";

// Synthetic data only (constitution 5.6). Each project edits its own synthetic
// User's workouts, so the phone and desktop runs never race.

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

async function signInFresh(page: Page) {
  await signInAs(page, `templates-${test.info().project.name}`);
  await landsOnToday(page);
  const headers = { Origin: new URL(page.url()).origin };
  const reset = await page.request.patch("/api/profile", {
    data: { time_zone: "America/New_York", units: "us" },
    headers,
  });
  expect(reset.ok()).toBe(true);
  // A run stopped early leaves workouts behind; start from none.
  const found = await page.request.get("/api/templates");
  for (const template of (await found.json()).templates) {
    await page.request.delete(`/api/templates/${template.id}`, { headers });
  }
  await page.reload();
}

test("Workouts creates a template with set targets, refuses a bad set, and edits it", async ({
  browser,
}) => {
  const page = await browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: "America/New_York",
    locale: "en-US",
  });
  await signInFresh(page);
  // Workouts lives in Week's Training setup, where plans copy their targets from.
  await expect(
    page.getByRole("region", { name: "Training" }).getByRole("button", { name: "Workouts" }),
  ).toHaveCount(0);
  await page.getByRole("link", { name: "Week" }).first().click();
  const setup = page.getByRole("region", { name: "Training setup" });
  await setup.getByRole("button", { name: "Workouts" }).click();
  const list = page.getByRole("dialog", { name: "Your workouts" });
  await expect(list.getByText("No workouts yet.")).toBeVisible();
  await shot(page, "templates-empty");

  // Strength A: a warm-up and 3 × 5 at 135 lb of squat, then a 45 s plank.
  await list.getByRole("button", { name: "New workout" }).click();
  const sheet = page.getByRole("dialog", { name: "New workout" });
  await sheet.getByLabel("Name").fill("Strength A");
  await sheet.getByRole("button", { name: "Add exercise" }).click();
  await sheet.getByLabel("Exercise 1").selectOption({ label: "Back squat" });
  await sheet.getByLabel("Back squat set 1 reps").fill("5");
  await sheet.getByLabel("Back squat set 1 load in lb, optional").fill("135");
  await sheet.getByLabel("Back squat set 1 rest in seconds, optional").fill("180");
  // Add set repeats the last working set, as in 3 × 5.
  await sheet.getByRole("button", { name: "Add a set of Back squat" }).click();
  await sheet.getByRole("button", { name: "Add a set of Back squat" }).click();
  await expect(sheet.getByLabel("Back squat set 3 load in lb, optional")).toHaveValue("135");
  await sheet.getByRole("button", { name: "Add a warm-up set of Back squat" }).click();
  await sheet.getByLabel("Back squat set W reps").fill("5");
  await sheet.getByRole("button", { name: "Add exercise" }).click();
  await sheet.getByLabel("Exercise 2").selectOption({ label: "Plank" });
  // A plank is held for time: a blank time is refused before anything is sent.
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet.getByRole("alert")).toContainText("Plank, set 1: give the seconds");
  await shot(page, "templates-set-refused");
  await sheet.getByLabel("Plank set 1 seconds").fill("45");
  await expect(sheet.getByRole("alert")).toHaveCount(0);
  await shot(page, "templates-editor");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();

  const workouts = page.getByRole("dialog", { name: "Your workouts" });
  const strengthA = workouts.getByRole("button", { name: /Strength A/ });
  await expect(strengthA).toContainText("Strength · 2 exercises · Back squat 3 × 5 at 135 lb");
  await shot(page, "templates-list");

  // It reads back as typed; changing the load replaces the whole list.
  await strengthA.click();
  const edit = page.getByRole("dialog", { name: "Strength A" });
  await expect(edit.getByText("Workouts already planned keep their own copy.")).toBeVisible();
  await expect(edit.getByLabel("Back squat set W reps")).toHaveValue("5");
  await expect(edit.getByLabel("Back squat set 2 load in lb, optional")).toHaveValue("135");
  await expect(edit.getByLabel("Plank set 1 seconds")).toHaveValue("45");
  for (const n of [1, 2, 3]) {
    await edit.getByLabel(`Back squat set ${n} reps`).fill("8-12");
    await edit.getByLabel(`Back squat set ${n} load in lb, optional`).fill("115");
  }
  await shot(page, "templates-edit");
  await edit.getByRole("button", { name: "Save" }).click();
  await expect(edit).toBeHidden();
  await expect(workouts.getByRole("button", { name: /Strength A/ })).toContainText(
    "Back squat 3 × 8–12 at 115 lb",
  );

  // Removing it empties the list.
  await workouts.getByRole("button", { name: /Strength A/ }).click();
  await page
    .getByRole("dialog", { name: "Strength A" })
    .getByRole("button", { name: "Remove", exact: true })
    .click();
  await expect(workouts.getByText("No workouts yet.")).toBeVisible();
  await workouts.getByRole("button", { name: "Done" }).click();
  await expect(workouts).toBeHidden();
  await page.close();
});
