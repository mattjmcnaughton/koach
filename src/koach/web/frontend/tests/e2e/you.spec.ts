import { type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";
import { routeOnce } from "./routes";

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
  });
}

// Each project signs in its own synthetic User, so changing or deleting it leaves
// the Sign-in other specs share alone, and the two projects never race.
async function signInFresh(page: Page) {
  await signInAs(page, `erase-${test.info().project.name}`);
  await landsOnToday(page);
  await page.goto("/you");
  await expect(page.getByRole("link", { name: /Profile/ })).toBeVisible();
}

test("You changes the time zone and units, and keeps them", async ({ browser }) => {
  const page = await browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: "America/New_York",
    locale: "en-US",
  });
  await signInFresh(page);
  await page.getByRole("link", { name: /Profile/ }).click();
  await expect(page).toHaveURL(/\/you\/profile$/);
  // A run stopped before its delete leaves this User behind, so start from known values.
  const reset = await page.request.patch("/api/profile", {
    data: { time_zone: "America/New_York", units: "us" },
    headers: { Origin: new URL(page.url()).origin },
  });
  expect(reset.ok()).toBe(true);
  await page.reload();
  await expect(page.getByLabel("Time zone")).toHaveValue("America/New_York");
  await expect(page.getByRole("radio", { name: /US/ })).toBeChecked();
  const save = page.getByRole("button", { name: "Save" });
  await expect(save).toBeDisabled();
  await shot(page, "you-profile");

  await page.getByLabel("Time zone").selectOption("Europe/London");
  await page.getByRole("radio", { name: /Metric/ }).check();
  await expect(save).toBeEnabled();
  await save.click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await shot(page, "you-profile-saved");

  await page.reload();
  await expect(page.getByLabel("Time zone")).toHaveValue("Europe/London");
  await expect(page.getByRole("radio", { name: /Metric/ })).toBeChecked();

  // A change made on another device shows when Koach comes back to the front,
  // instead of a stale form that Save would write back.
  await page.request.patch("/api/profile", {
    data: { time_zone: "Asia/Tokyo" },
    headers: { Origin: new URL(page.url()).origin },
  });
  await page.evaluate(() => window.dispatchEvent(new Event("visibilitychange")));
  await expect(page.getByLabel("Time zone")).toHaveValue("Asia/Tokyo");
  await expect(page.getByRole("button", { name: "Save" })).toBeDisabled();
  await page.close();
});

test("a failed save keeps the choices and offers Save again", async ({ page }) => {
  await page.goto("/you/profile");
  await expect(page.getByLabel("Time zone")).toBeVisible();
  await page.route("**/api/profile", (route) =>
    route.request().method() === "PATCH" ? route.abort() : route.fallback(),
  );
  await page.getByLabel("Time zone").selectOption("Asia/Tokyo");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("alert")).toHaveText(/didn't reach Koach/);
  await expect(page.getByLabel("Time zone")).toHaveValue("Asia/Tokyo");
  await expect(page.getByRole("button", { name: "Save again" })).toBeEnabled();
  await shot(page, "you-profile-failed");
});

test("Delete all my data asks first, then deletes and signs out", async ({ browser }) => {
  const page = await browser.newPage({ storageState: { cookies: [], origins: [] } });
  await signInFresh(page);
  await page.getByRole("button", { name: "Delete all my data" }).click();
  const sheet = page.getByRole("dialog", { name: "Delete all your data?" });
  await expect(sheet).toBeVisible();
  await expect(sheet).toContainText("Neon's restore history");
  await expect(sheet).toContainText("Logfire's model traces");
  await shot(page, "you-delete-confirm");

  // Cancel changes nothing.
  await sheet.getByRole("button", { name: "Cancel" }).click();
  await expect(sheet).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("button", { name: "Delete all my data" })).toBeVisible();

  // A refusal from Koach says nothing was deleted; a lost connection can't say that.
  await page.getByRole("button", { name: "Delete all my data" }).click();
  await routeOnce(page, "**/api/delete-all-my-data", (route) =>
    route.fulfill({
      status: 500,
      json: { error: { code: "internal_error", message: "Synthetic.", details: [] } },
    }),
  );
  await sheet.getByRole("button", { name: "Delete everything" }).click();
  await expect(sheet.getByRole("alert")).toHaveText(/nothing was deleted/);
  await shot(page, "you-delete-failed");
  await routeOnce(page, "**/api/delete-all-my-data", (route) => route.abort());
  await sheet.getByRole("button", { name: "Delete again" }).click();
  await expect(sheet.getByRole("alert")).toHaveText(/if it already went through/);

  await sheet.getByRole("button", { name: "Delete again" }).click();
  await expect(page).toHaveURL(/\/sign-in$/);
  await page.goto("/you");
  await expect(page).toHaveURL(/\/sign-in$/);
  await page.close();
});
