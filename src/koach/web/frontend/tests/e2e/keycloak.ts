import { type Page, expect } from "@playwright/test";

// Signs in through the real Keycloak realm in tests/keycloak/koach-realm.json.
export async function signInAs(page: Page, username: string) {
  await page.goto("/sign-in");
  await page.getByRole("button", { name: /^Sign in/ }).click();
  await page.getByRole("textbox", { name: "Username or email" }).fill(username);
  await page.getByRole("textbox", { name: "Password" }).fill("synthetic-password");
  await page.getByRole("button", { name: "Sign In" }).click();
}

export async function landsOnToday(page: Page) {
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
}
