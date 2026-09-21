import { type Page, expect, test } from "@playwright/test";

async function signIn(page: Page): Promise<void> {
  await page.goto("/login");
  await page.getByRole("link", { name: "Continue to Koach" }).click();
  await page.locator("#username").fill("owner");
  await page.locator("#password").fill("owner-dev");
  await page.locator("#kc-login").click();
  await expect(page).toHaveURL(/\/seasons$/);
}

async function createSeason(page: Page, name: string, start: string, end = ""): Promise<string> {
  await page.getByLabel("Season name").fill(name);
  await page.getByLabel("Start date").fill(start);
  await page.getByLabel("End date (optional)").fill(end);
  const responsePromise = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/seasons") &&
      response.request().method() === "POST" &&
      response.status() === 201,
  );
  await page.getByRole("button", { name: "Create season" }).click();
  return (await (await responsePromise).json()).id as string;
}

async function addGoal(page: Page, description: string, strategy: string): Promise<string> {
  await page.getByLabel("Goal", { exact: true }).fill(description);
  await page.getByLabel("Strategy (optional)").fill(strategy);
  const responsePromise = page.waitForResponse(
    (response) =>
      response.url().includes("/goals") &&
      response.request().method() === "POST" &&
      response.status() === 201,
  );
  await page.getByRole("button", { name: "Add goal" }).click();
  return (await (await responsePromise).json()).id as string;
}

test("owner creates, edits, switches, revisits, and reloads seasons", async ({
  page,
}, testInfo) => {
  await signIn(page);

  const q3Id = await createSeason(page, "2026 Q3", "2026-07-01", "2026-09-30");
  await page.goto(`/seasons/${q3Id}`);
  await expect(page.getByRole("heading", { name: "2026 Q3" })).toBeVisible();

  await addGoal(
    page,
    "Cut out alcohol",
    "Make an alcohol-free drink the default at home and when socializing.",
  );
  const cyclingId = await addGoal(
    page,
    "Start cycling",
    "Build consistency through short, accessible rides.",
  );
  await page.getByRole("button", { name: "Edit Start cycling" }).click();
  await page
    .locator(`#goal-${cyclingId}-strategy`)
    .fill("Build consistency through short rides and one weekend café ride.");
  await page.getByRole("button", { name: "Save goal" }).click();
  await expect(page.getByText("one weekend café ride", { exact: false })).toBeVisible();

  await page.getByRole("button", { name: "Edit season" }).click();
  await page.getByLabel("End date (optional)").fill("");
  await page.getByRole("button", { name: "Save season" }).click();
  await page.getByRole("button", { name: "Make current" }).click();
  await expect(page.getByText("Current season", { exact: true })).toBeVisible();

  await page.goto("/seasons");
  const q4Id = await createSeason(page, "2026 Q4", "2026-10-01", "2026-12-31");
  await page.goto(`/seasons/${q4Id}`);
  await expect(page.getByText("No goals yet.", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Make current" }).click();

  await page.goto(`/seasons/${q3Id}`);
  await page.reload();
  await expect(page.getByText("Previous season")).toBeVisible();
  await expect(page.getByText("Cut out alcohol")).toBeVisible();
  await expect(page.getByText("one weekend café ride", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Make current" }).click();

  await page.goto("/seasons");
  await expect(page.getByText("Current season", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "2026 Q3" })).toBeVisible();
  await expect(page.getByRole("link", { name: "2026 Q4" }).first()).toBeVisible();

  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w4-seasons-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }
});
