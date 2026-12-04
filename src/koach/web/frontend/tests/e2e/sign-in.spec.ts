import { type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
  });
}

test.describe("signed out", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("every screen sends a signed-out person to sign in", async ({ page }) => {
    for (const path of ["/", "/today", "/you"]) {
      await page.goto(path);
      await expect(page).toHaveURL(/\/sign-in$/);
    }
    await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);
    await shot(page, "sign-in");
  });

  test("signing in lands on Today", async ({ page }) => {
    await signInAs(page, "grace");
    await landsOnToday(page);
  });

  test("a visitor can request access from the sign-in page", async ({ page }) => {
    await page.goto("/sign-in");
    // The email field waits behind a quiet link, so Sign in is the one card.
    await expect(page.getByRole("textbox", { name: "Your email" })).toHaveCount(0);
    await page.getByRole("button", { name: "Request access" }).click();
    await shot(page, "request-access");
    const email = page.getByRole("textbox", { name: "Your email" });
    await expect(email).toBeFocused();
    await email.fill("not-an-address");
    await page.getByRole("button", { name: "Request access" }).click();
    // The browser's own check stops it before Koach sees it.
    await expect(page.getByText("You're on the list.")).toHaveCount(0);
    await email.fill(`visitor-${test.info().project.name}@example.test`);
    await page.getByRole("button", { name: "Request access" }).click();
    await expect(page.getByText("You're on the list.")).toBeVisible();
    await shot(page, "request-access-sent");
  });

  test("an address not on the list gets the friendly page", async ({ page }) => {
    await signInAs(page, "outsider");
    await expect(page).toHaveURL(/\/sign-in\?refused=not_allowed$/);
    await expect(page.getByRole("heading", { name: "Not on the list yet" })).toBeVisible();
    // The request form is the next step, so it has focus.
    await expect(page.getByRole("textbox", { name: "Your email" })).toBeFocused();
    await shot(page, "not-allowed");
    // Use another account asks Keycloak who is signing in again.
    await page.getByRole("button", { name: /Use another account/ }).click();
    await expect(page.getByRole("textbox", { name: "Password" })).toBeVisible();
  });

  test("an unverified address is told what to do", async ({ page }) => {
    await signInAs(page, "unverified");
    await expect(page.getByRole("alert")).toHaveText(/isn't confirmed yet/);
    await shot(page, "unverified");
  });
});

test("You signs out, and Koach and Keycloak both forget the person", async ({ browser }) => {
  // Its own Sign-in, so ending it leaves the one other specs share alone.
  const page = await browser.newPage({ storageState: { cookies: [], origins: [] } });
  await signInAs(page, "ada");
  await landsOnToday(page);
  await page.goto("/you");
  // The sidebar's foot names the person too; You's own section is the one that signs out.
  await expect(page.getByLabel("Signed in").getByText("ada@example.test")).toBeVisible();
  await shot(page, "you-signed-in");
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(/\/sign-in$/);
  await page.goto("/today");
  await expect(page).toHaveURL(/\/sign-in$/);
  // Keycloak's session ended too, so it asks again instead of signing straight in.
  await page.getByRole("button", { name: /^Sign in/ }).click();
  await expect(page.getByRole("textbox", { name: "Password" })).toBeVisible();
});
