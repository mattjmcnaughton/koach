import { type Page, expect, test } from "@playwright/test";

interface RealmUser {
  username: string;
  password: string;
}

const OWNER = { username: "owner", password: "owner-dev" };
const DENIED = { username: "denied", password: "denied-dev" };

async function signIn(page: Page, user: RealmUser): Promise<void> {
  await page.goto("/login");
  await page.getByRole("link", { name: "Continue to Koach" }).click();
  await page.locator("#username").fill(user.username);
  await page.locator("#password").fill(user.password);
  await page.locator("#kc-login").click();
}

test("owner signs in, keeps failed input, persists time zone, and signs out", async ({
  page,
}, testInfo) => {
  await signIn(page, OWNER);
  await expect(page).toHaveURL(/\/seasons$/);
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Ready when real life happens." })).toBeVisible();

  const timeZone = page.getByLabel("Time zone");
  await timeZone.fill("Not/A_Real_Zone");
  await page.getByRole("button", { name: "Save time zone" }).click();
  await expect(page.getByRole("alert")).toContainText("valid IANA time zone");
  await expect(timeZone).toHaveValue("Not/A_Real_Zone");

  await timeZone.fill("America/New_York");
  await page.getByRole("button", { name: "Save time zone" }).click();
  await expect(page.getByText("Time zone saved.")).toBeVisible();

  await page.goto("/account");
  await expect(page).toHaveURL(/\/account$/);
  await expect(page.getByLabel("Time zone")).toHaveValue("America/New_York");
  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w3-account-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }

  const logoutResponse = page.waitForResponse(
    (response) => response.url().endsWith("/auth/logout") && response.status() === 204,
  );
  await page.getByRole("button", { name: "Sign out" }).click();
  await logoutResponse;
  await expect(page).toHaveURL(/\/login$/);

  await page.goto("/account");
  await expect(page).toHaveURL(/\/login$/);
});

test("valid provider identity outside the owner allowlist is denied", async ({ page }) => {
  await signIn(page, DENIED);
  await expect(page).toHaveURL(/\/login\?error=access_denied$/);
  await expect(page.getByRole("alert")).toHaveText("This account does not have access to Koach.");
  const session = await page.request.get("/api/v1/auth/session");
  expect(session.status()).toBe(200);
  await expect(session.json()).resolves.toEqual({
    authenticated: false,
    account: null,
  });
});
