import { type Page, expect, test } from "@playwright/test";

const tabs = ["Today", "Week", "Season", "You"];

// Chromium exposes no safe area on its own, so the test sets one as an iPhone
// would and reads the padding the browser resolves.
async function setSafeArea(page: Page, insets: { top: number; bottom: number; left: number }) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setSafeAreaInsetsOverride", { insets: { ...insets, right: 0 } });
}

function computed(page: Page, selector: "nav" | "shell", property: string) {
  const locator =
    selector === "nav"
      ? page.getByRole("navigation", { name: "Main" })
      : page.locator("main").locator("..");
  return () => locator.evaluate((el, p) => getComputedStyle(el).getPropertyValue(p), property);
}

test("opening Koach lands on Today", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
});

test("each tab opens from the navigation", async ({ page }, testInfo) => {
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Main" });
  for (const tab of [...tabs.slice(1), tabs[0]]) {
    await nav.getByRole("link", { name: tab }).click();
    await expect(page).toHaveURL(new RegExp(`/${tab.toLowerCase()}$`));
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(tab);
    await expect(nav.getByRole("link", { name: tab })).toHaveAttribute("aria-current", "page");
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: testInfo.outputPath(`${testInfo.project.name}-${tab.toLowerCase()}.png`),
    });
  }
});

// A control's hit area: its box, grown to 44 × 44 where tap-44 extends it (design.md).
const hitArea = (el: Element) => {
  const box = el.getBoundingClientRect();
  const grown = el.classList.contains("tap-44") ? 44 : 0;
  return { width: Math.max(box.width, grown), height: Math.max(box.height, grown) };
};

test("every tap target is at least 44 × 44 px", async ({ page }) => {
  await page.goto("/");
  for (const tab of tabs) {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: tab }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(tab);
    const targets = page.locator("a, button, input, select, textarea, [role=button], [tabindex]");
    await expect(targets).not.toHaveCount(0);
    for (const target of await targets.all()) {
      expect(
        await target.boundingBox(),
        await target.evaluate((el) => el.outerHTML),
      ).not.toBeNull();
      const box = await target.evaluate(hitArea);
      expect(box.width).toBeGreaterThanOrEqual(44);
      expect(box.height).toBeGreaterThanOrEqual(44);
    }
  }
});

test("headings and text use Koach's own fonts", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
  // A missing font file falls back to the system stack silently, so check the faces loaded.
  await expect
    .poll(() =>
      page.evaluate(async () => {
        await document.fonts.ready;
        return [...document.fonts]
          .filter((face) => face.status === "loaded")
          .map((face) => `${face.family} ${face.style}`)
          .sort();
      }),
    )
    .toEqual(["Koach Sans normal", "Koach Serif normal"]);
  const family = (selector: string) =>
    page
      .locator(selector)
      .first()
      .evaluate((el) => getComputedStyle(el).fontFamily);
  expect(await family("h1")).toMatch(/^"Koach Serif"/);
  expect(await family("main p")).toMatch(/^"Koach Sans"/);
});

test("nothing scrolls sideways", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBe(0);
});

test.describe("phone", () => {
  test.skip(({ viewport }) => (viewport?.width ?? 0) >= 768, "phone layout only");

  test("the tab bar sits at the bottom edge and clears the home indicator", async ({ page }) => {
    await page.goto("/");
    const nav = page.getByRole("navigation", { name: "Main" });
    await expect(nav.getByRole("link", { name: "Today" })).toBeVisible();
    const box = await nav.boundingBox();
    expect(box?.y ?? 0).toBeGreaterThan(700);
    expect(box?.width).toBe(390);

    // Without a home indicator the tab bar keeps a small minimum.
    await expect.poll(computed(page, "nav", "padding-bottom")).toBe("4px");
    await expect.poll(computed(page, "shell", "padding-top")).toBe("0px");

    await setSafeArea(page, { top: 47, bottom: 34, left: 0 });
    await expect.poll(computed(page, "nav", "padding-bottom")).toBe("34px");
    await expect.poll(computed(page, "shell", "padding-top")).toBe("47px");
  });
});

test.describe("desktop", () => {
  test.skip(({ viewport }) => (viewport?.width ?? 0) < 768, "wide layout only");

  test("the navigation is a full-height sidebar beside the content", async ({ page }) => {
    await page.goto("/");
    const nav = page.getByRole("navigation", { name: "Main" });
    // The logo; the Koach tab is the phone's alone.
    await expect(nav.getByText("Koach").first()).toBeVisible();
    const sidebar = await nav.boundingBox();
    expect(sidebar).toMatchObject({ x: 0, y: 0, height: 900 });
    expect(sidebar?.width ?? 0).toBeLessThan(260);

    // The tabs are stacked, and the content starts right of the sidebar.
    const today = await nav.getByRole("link", { name: "Today" }).boundingBox();
    const week = await nav.getByRole("link", { name: "Week" }).boundingBox();
    expect(week?.y ?? 0).toBeGreaterThan(today?.y ?? 0);
    const heading = await page.getByRole("heading", { level: 1 }).boundingBox();
    expect(heading?.x ?? 0).toBeGreaterThan(sidebar?.width ?? 0);
  });

  test("the sidebar clears a notch at the left edge", async ({ page }) => {
    await page.goto("/");
    await expect.poll(computed(page, "nav", "padding-left")).toBe("12px");
    await setSafeArea(page, { top: 0, bottom: 21, left: 47 });
    await expect.poll(computed(page, "nav", "padding-left")).toBe("47px");
  });
});
