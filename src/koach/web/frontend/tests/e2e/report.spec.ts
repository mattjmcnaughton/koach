import { type Page, expect, test } from "@playwright/test";

// Report (issue #34, ADR 0022): the corner button and Ctrl/⌘ + . open a one-line
// note that Koach keeps with the screen and route; You › Reports lists them.
// Synthetic data only.

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  // The sheet rises and fades in; capture it once it has settled.
  await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished)));
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
  });
}

test("the corner button saves a note with only this screen and route", async ({ page }) => {
  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
  await shot(page, "report-button");

  await page.getByRole("button", { name: "Report" }).click();
  const sheet = page.getByRole("dialog", { name: "Report" });
  await expect(sheet.getByText(/Only you see it/)).toBeVisible();
  await expect(sheet.getByRole("definition")).toHaveText(["Today", "/today"]);

  const sent: unknown[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/api/reports")) sent.push(request.postDataJSON());
  });
  await sheet.getByRole("textbox").fill("Synthetic: the add row jumps after saving");
  await shot(page, "report-sheet");
  await sheet.getByRole("button", { name: "Save" }).click();

  await expect(page.getByText("Report saved.")).toBeVisible();
  await expect(sheet).toBeHidden();
  expect(sent).toEqual([
    {
      id: expect.any(String),
      note: "Synthetic: the add row jumps after saving",
      screen: "Today",
      route: "/today",
    },
  ]);

  await page.goto("/you/reports");
  const listed = page.getByRole("region", { name: "Your reports" });
  await expect(listed.getByText("Synthetic: the add row jumps after saving").first()).toBeVisible();
  await shot(page, "report-list");
});

test("Ctrl + . opens it on any screen, and a failed filing keeps the note", async ({ page }) => {
  await page.goto("/you/reminders");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Reminders");
  await page.keyboard.press("Control+.");
  const sheet = page.getByRole("dialog", { name: "Report" });
  await expect(sheet.getByRole("definition")).toHaveText(["You › Reminders", "/you/reminders"]);

  await page.route("**/api/reports", (route) =>
    route.fulfill({
      status: 500,
      contentType: "application/json",
      json: {
        error: {
          code: "internal_error",
          message: "Something went wrong.",
          details: [],
        },
      },
    }),
  );
  await sheet.getByRole("textbox").fill("Synthetic: the times don't save");
  await sheet.getByRole("textbox").press("Enter");
  await expect(sheet.getByRole("alert")).toHaveText(
    "That didn't reach Koach. What you typed is still here.",
  );
  await expect(sheet.getByRole("button", { name: "Save again" })).toBeVisible();
  await expect(sheet.getByRole("textbox")).toHaveValue("Synthetic: the times don't save");
  await shot(page, "report-failed");

  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
});
