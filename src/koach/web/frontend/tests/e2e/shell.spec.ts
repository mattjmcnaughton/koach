import { type Page, expect, test } from "@playwright/test";

const tabs = ["Today", "Week", "Season", "You"];

// Chromium exposes no safe area on its own, so the test sets one as an iPhone
// with a home indicator would and reads the padding the browser resolves.
async function setSafeArea(page: Page, top: number, bottom: number) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setSafeAreaInsetsOverride", {
    insets: { top, bottom, left: 0, right: 0 },
  });
}

test("opening Koach lands on Today", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
});

test("each tab opens from the tab bar", async ({ page }, testInfo) => {
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Main" });
  for (const tab of [...tabs.slice(1), tabs[0]]) {
    await nav.getByRole("link", { name: tab }).click();
    await expect(page).toHaveURL(new RegExp(`/${tab.toLowerCase()}$`));
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(tab);
    await expect(nav.getByRole("link", { name: tab })).toHaveAttribute("aria-current", "page");
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: testInfo.outputPath(`tab-${tab.toLowerCase()}.png`) });
  }
});

test("content clears the notch and the tab bar clears the home indicator", async ({ page }) => {
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Main" });
  const shell = page.locator("main").locator("..");
  const padding = (locator: typeof nav, side: string) =>
    locator.evaluate((el, side) => getComputedStyle(el).getPropertyValue(side), side);

  // Without a home indicator the tab bar keeps a small minimum.
  await expect.poll(() => padding(nav, "padding-bottom")).toBe("4px");
  await expect.poll(() => padding(shell, "padding-top")).toBe("0px");

  await setSafeArea(page, 47, 34);
  await expect.poll(() => padding(nav, "padding-bottom")).toBe("34px");
  await expect.poll(() => padding(shell, "padding-top")).toBe("47px");
});

test("every tap target is at least 44 × 44 px", async ({ page }) => {
  await page.goto("/");
  for (const tab of tabs) {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: tab }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(tab);
    const targets = page.locator("a, button, input, select, textarea, [role=button], [tabindex]");
    await expect(targets).not.toHaveCount(0);
    for (const target of await targets.all()) {
      const box = await target.boundingBox();
      expect(box, await target.evaluate((el) => el.outerHTML)).not.toBeNull();
      expect(box?.width ?? 0).toBeGreaterThanOrEqual(44);
      expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
    }
  }
});
