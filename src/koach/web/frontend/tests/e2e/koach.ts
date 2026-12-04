import type { Page } from "@playwright/test";

/** Koach's way in: the centre tab on a phone, the Tell Koach field from md up. */
export function koachOpener(page: Page) {
  return page.locator(
    'nav[aria-label="Main"] button[aria-haspopup=dialog]:visible, .tell-koach-dock button[aria-haspopup=dialog]:visible',
  );
}

/** Today's one way to add: + Add, then a choice from its sheet, in Week's words. */
export async function addToToday(page: Page, choice: string) {
  await page
    .getByRole("region", { name: "Today's log" })
    .getByRole("button", { name: "Add", exact: true })
    .click();
  await page
    .getByRole("dialog", { name: "Add to today" })
    .getByRole("button", { name: choice, exact: true })
    .click();
}
