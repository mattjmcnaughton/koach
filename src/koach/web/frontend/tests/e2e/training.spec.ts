import { type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";

// Synthetic data only (constitution 5.6). Each project records into its own
// synthetic User, so the phone and desktop runs never race.

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

function today(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());
}

async function signInFresh(page: Page) {
  await signInAs(page, `training-${test.info().project.name}`);
  await landsOnToday(page);
  const headers = { Origin: new URL(page.url()).origin };
  const reset = await page.request.patch("/api/profile", {
    data: { time_zone: "America/New_York", units: "us" },
    headers,
  });
  expect(reset.ok()).toBe(true);
  // A run stopped early leaves rows behind; start from an empty day.
  const day = today();
  const entries = await page.request.get(`/api/entries?from=${day}&to=${day}`);
  for (const entry of (await entries.json()).entries) {
    await page.request.delete(`/api/entries/${entry.id}`, { headers });
  }
  await page.reload();
  await expect(page.getByText("Nothing recorded yet today.")).toBeVisible();
}

test("Today logs a strength workout with sets, a run, and the exercise library's records", async ({
  browser,
}) => {
  const page = await browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: "America/New_York",
    locale: "en-US",
  });
  await signInFresh(page);
  const log = page.getByRole("region", { name: "Today's log" });

  // A strength session: a warm-up and two working sets of bench, and pull-ups at
  // bodyweight. A third bench set is left blank, so it is left out.
  await log.getByRole("button", { name: "Log a workout" }).click();
  const sheet = page.getByRole("dialog", { name: "Log a workout" });
  await sheet.getByLabel("Time").fill("06:30");
  await sheet.getByLabel("Minutes").fill("50");
  await sheet.getByRole("button", { name: "Add exercise" }).click();
  await sheet.getByLabel("Exercise 1").selectOption({ label: "Bench press" });
  await sheet.getByRole("button", { name: "Add a warm-up set of Bench press" }).click();
  await sheet.getByLabel("Bench press set W reps").fill("10");
  await sheet.getByLabel("Bench press set W load in lb").fill("45");
  await sheet.getByLabel("Bench press set 1 reps").fill("5");
  await sheet.getByLabel("Bench press set 1 load in lb").fill("135");
  await sheet.getByLabel("Bench press set 1 effort, optional").fill("8");
  await sheet.getByRole("button", { name: "Add a set of Bench press" }).click();
  await sheet.getByLabel("Bench press set 2 reps").fill("5");
  await sheet.getByLabel("Bench press set 2 load in lb").fill("135");
  await sheet.getByRole("button", { name: "Add a set of Bench press" }).click();
  await sheet.getByRole("button", { name: "Add exercise" }).click();
  await sheet.getByLabel("Exercise 2").selectOption({ label: "Pull-up" });
  await sheet.getByLabel("Pull-up set 1 reps").fill("8");
  await sheet.getByRole("button", { name: "Pull-up set 1: bodyweight", exact: true }).click();
  await expect(
    sheet.getByRole("button", { name: "Pull-up set 1: bodyweight. Tap to add load." }),
  ).toHaveAttribute("aria-pressed", "true");
  await shot(page, "training-session-sheet");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();
  const strength = log.getByRole("button", { name: /Strength workout/ });
  await expect(strength).toContainText("2 exercises · 3 working sets · 50 min");

  // A run with only its distance; what was left blank stays unknown.
  await log.getByRole("button", { name: "Log a workout" }).click();
  const run = page.getByRole("dialog", { name: "Log a workout" });
  await run.getByLabel("Activity").selectOption("run");
  await run.getByLabel("Time").fill("18:10");
  await run.getByLabel("Miles").fill("3.1");
  await run.getByRole("button", { name: "Save" }).click();
  await expect(run).toBeHidden();
  await expect(log.getByRole("button", { name: /Run workout/ })).toContainText("3.1 mi");
  await shot(page, "training-today");

  // The saved session reads back as it was typed, blank set left out.
  await strength.click();
  const edit = page.getByRole("dialog", { name: "Strength workout" });
  await expect(edit.getByLabel("Bench press set 1 load in lb")).toHaveValue("135");
  await expect(edit.getByLabel("Bench press set W reps")).toHaveValue("10");
  await expect(edit.getByLabel("Bench press set 3 reps")).toHaveCount(0);
  await expect(
    edit.getByRole("button", { name: "Pull-up set 1: bodyweight. Tap to add load." }),
  ).toBeVisible();
  // An effort out of range is refused, and what was typed stays.
  await edit.getByLabel("Effort 1–10").fill("11");
  await edit.getByRole("button", { name: "Save" }).click();
  await expect(edit.getByRole("alert")).toContainText("effort is 1 to 10");
  await expect(edit.getByRole("button", { name: "Save again" })).toBeVisible();
  await shot(page, "training-edit-refused");
  await edit.getByLabel("Effort 1–10").fill("7");
  // Changing one set resends the others; their untouched lb loads go back in
  // kg as stored (135 lb is 61.23496995 kg), and are accepted.
  await edit.getByLabel("Bench press set 1 effort, optional").fill("9");
  await edit.getByRole("button", { name: "Save again" }).click();
  await expect(edit).toBeHidden();
  await expect(strength).toContainText("effort 7");
  await strength.click();
  await expect(edit.getByLabel("Bench press set 1 effort, optional")).toHaveValue("9");
  await expect(edit.getByLabel("Bench press set 2 load in lb")).toHaveValue("135");
  await edit.getByRole("button", { name: "Close" }).click();
  await expect(edit).toBeHidden();

  // The library, on Week's Training setup, shows bench's records: the warm-up never counts.
  await page.getByRole("link", { name: "Week" }).first().click();
  await page
    .getByRole("region", { name: "Training setup" })
    .getByRole("button", { name: "Exercise library" })
    .click();
  const library = page.getByRole("dialog", { name: "Exercise library" });
  await library.getByRole("button", { name: /^Bench press/ }).click();
  await expect(library.getByLabel("Records for Bench press")).toContainText("Est. one-rep max");
  await expect(library.getByLabel("Records for Bench press")).toContainText("157.5 lb");
  await expect(library.getByLabel("Records for Bench press")).toContainText("2 × 5");
  await expect(library.getByLabel("Records for Bench press")).toContainText("5+ reps");
  await expect(library.getByLabel("Records for Bench press")).not.toContainText("45 lb");
  await shot(page, "training-library-records");

  // A name another exercise has, in any case, is refused and nothing changes.
  await library.getByRole("button", { name: "Edit Bench press" }).click();
  await library.getByLabel("Name").fill("back SQUAT");
  await library.getByRole("button", { name: "Save exercise" }).click();
  await expect(library.getByRole("alert")).toContainText("Your library already has back SQUAT.");
  await shot(page, "training-library-name-taken");
  // The form's own Cancel, inside the sheet.
  await library.getByRole("button", { name: "Cancel" }).first().click();
  await library.getByRole("button", { name: "Done" }).click();
  await expect(library).toBeHidden();
  await page.getByRole("link", { name: "Today" }).first().click();

  // Deleting the run removes it from the log.
  await log.getByRole("button", { name: /Run workout/ }).click();
  const remove = page.getByRole("dialog", { name: "Run workout" });
  await remove.getByRole("button", { name: "Delete" }).click();
  await expect(remove).toBeHidden();
  await expect(log.getByRole("button", { name: /Run workout/ })).toHaveCount(0);
  await expect(strength).toBeVisible();
  await page.close();
});
