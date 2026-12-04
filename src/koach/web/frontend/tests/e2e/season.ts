import { type Page, expect } from "@playwright/test";

// Season's goals and systems (mocks 4 and 7). A goal opens from its card: in a
// sheet on a phone, beside the list where Season is wide. Either way its detail
// is a region named for it. A system is a row that opens in place to its habits.

export async function openGoal(page: Page, title: string) {
  await page
    .getByRole("article", { name: title, exact: true })
    .getByRole("button", { name: title, exact: true })
    .click();
  const detail = page.getByRole("region", { name: title, exact: true });
  await expect(detail).toBeVisible();
  return detail;
}

/** Closes the goal's sheet, where it opened in one. */
export async function closeGoal(page: Page, title: string) {
  const sheet = page.getByRole("dialog", { name: title, exact: true });
  if (await sheet.isVisible()) {
    await sheet.getByRole("button", { name: "Close" }).click();
    await expect(sheet).toBeHidden();
  }
}

export async function openSystem(page: Page, title: string) {
  const system = page.getByRole("listitem", { name: title, exact: true });
  const toggle = system.locator("button[aria-controls]").first();
  if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  return system;
}

/** Opens every system, for checks across all the season's habits. */
export async function openSystems(page: Page) {
  const closed = page
    .getByRole("region", { name: "Systems" })
    .locator('button[aria-controls^="system-"][aria-expanded="false"]');
  await expect(page.getByRole("region", { name: "Systems" })).toBeVisible();
  while ((await closed.count()) > 0) await closed.first().click();
}
