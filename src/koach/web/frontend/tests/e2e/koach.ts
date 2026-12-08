import type { Browser, BrowserContextOptions, Page } from "@playwright/test";

/**
 * The instant date-dependent specs run at: Sunday 22:30 in New York, already
 * Monday in UTC, the day boundary they once failed on.
 */
export const PINNED = new Date("2026-12-07T03:30:00Z");

/**
 * A page whose clock starts at `PINNED`, in the browser and in Koach: each of
 * its requests sends `X-Koach-Now` (tests/e2e/fake_open_meteo.py), so the
 * server reads the same day while other specs keep the real clock.
 */
export async function pinnedPage(browser: Browser, options: BrowserContextOptions = {}) {
  const page = await browser.newPage({
    ...options,
    extraHTTPHeaders: { "X-Koach-Now": PINNED.toISOString() },
  });
  await page.clock.install({ time: PINNED });
  return page;
}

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
