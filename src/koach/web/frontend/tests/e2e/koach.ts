import type { Page } from "@playwright/test";

/** Koach's way in: the centre tab on a phone, the Tell Koach field from md up. */
export function koachOpener(page: Page) {
  return page.locator(
    'nav[aria-label="Main"] button[aria-haspopup=dialog]:visible, .tell-koach-dock button[aria-haspopup=dialog]:visible',
  );
}
