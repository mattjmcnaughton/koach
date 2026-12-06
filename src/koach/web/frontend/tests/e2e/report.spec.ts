import { type Page, expect, test } from "@playwright/test";

// Report (issue #34): the corner button and Ctrl/⌘ + . open a one-line note that
// the server files as a public GitHub issue. The e2e app's fake GitHub files
// every report as #34, so nothing reaches the real repository. Synthetic data only.

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  // The sheet rises and fades in; capture it once it has settled.
  await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished)));
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
  });
}

test("the corner button files a note with only this screen and route", async ({ page }) => {
  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
  await shot(page, "report-button");

  await page.getByRole("button", { name: "Report" }).click();
  const sheet = page.getByRole("dialog", { name: "Report" });
  await expect(sheet.getByText("This becomes a public GitHub issue.")).toBeVisible();
  await expect(sheet.getByRole("definition")).toHaveText(["Today", "/today"]);

  const sent: unknown[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/api/reports")) sent.push(request.postDataJSON());
  });
  await sheet.getByRole("textbox").fill("Synthetic: the add row jumps after saving");
  await shot(page, "report-sheet");
  await sheet.getByRole("button", { name: "File report" }).click();

  await expect(page.getByText("Report filed as issue #34.")).toBeVisible();
  await expect(sheet).toBeHidden();
  expect(sent).toEqual([
    { note: "Synthetic: the add row jumps after saving", screen: "Today", route: "/today" },
  ]);
});

test("Ctrl + . opens it on any screen, and a failed filing keeps the note", async ({ page }) => {
  await page.goto("/you/reminders");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Reminders");
  await page.keyboard.press("Control+.");
  const sheet = page.getByRole("dialog", { name: "Report" });
  await expect(sheet.getByRole("definition")).toHaveText(["You › Reminders", "/you/reminders"]);

  await page.route("**/api/reports", (route) =>
    route.fulfill({
      status: 502,
      contentType: "application/json",
      json: {
        error: {
          code: "report_not_filed",
          message: "GitHub could not be reached, so the report wasn't filed.",
          details: [],
        },
      },
    }),
  );
  await sheet.getByRole("textbox").fill("Synthetic: the times don't save");
  await sheet.getByRole("textbox").press("Enter");
  await expect(sheet.getByRole("alert")).toHaveText(
    "GitHub could not be reached, so the report wasn't filed. Your note is still here.",
  );
  await expect(sheet.getByRole("textbox")).toHaveValue("Synthetic: the times don't save");
  await shot(page, "report-failed");

  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
});
