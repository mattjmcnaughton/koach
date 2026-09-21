import { type Page, expect, test } from "@playwright/test";

async function signIn(page: Page): Promise<void> {
  await page.goto("/login");
  await page.getByRole("link", { name: "Continue to Koach" }).click();
  await page.locator("#username").fill("owner");
  await page.locator("#password").fill("owner-dev");
  await page.locator("#kc-login").click();
  await expect(page).toHaveURL(/\/seasons$/);
}

async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const widths = await page.evaluate(() => ({
    client: document.documentElement.clientWidth,
    scroll: document.documentElement.scrollWidth,
  }));
  expect(widths.scroll).toBeLessThanOrEqual(widths.client);
}

async function expectVisibleKeyboardFocus(page: Page): Promise<void> {
  await page.evaluate(() => {
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  });
  await page.keyboard.press("Tab");
  const home = page.getByLabel("Koach home");
  await expect(home).toBeFocused();
  const outline = await home.evaluate((element) => {
    const style = getComputedStyle(element);
    return { style: style.outlineStyle, width: style.outlineWidth };
  });
  expect(outline.style).not.toBe("none");
  expect(outline.width).not.toBe("0px");
}

test("owner creates, edits, reloads, and archives reusable templates", async ({
  page,
}, testInfo) => {
  await signIn(page);
  await page.getByRole("link", { name: "Templates" }).click();
  await expect(page).toHaveURL(/\/templates$/);
  await expect(page.getByText("No templates yet.", { exact: false })).toBeVisible();
  await expectVisibleKeyboardFocus(page);
  await expect(page.getByText(/schedule|generate|drag and drop/i)).toHaveCount(0);
  await expectNoHorizontalOverflow(page);

  await page.getByRole("link", { name: "New template" }).click();
  await expectNoHorizontalOverflow(page);
  await page.getByLabel("Template name").fill("Strength A");
  await page.getByLabel("Exercise 1 name").fill("Squat");
  await page.getByLabel("Exercise 1 set 1 reps").fill("5");
  await page.getByLabel("Exercise 1 set 1 load").fill("100.500");
  await page.getByRole("button", { name: "Add set" }).click();
  await page.getByLabel("Exercise 1 set 2 reps").fill("8");
  await page.getByRole("button", { name: "Move exercise 1 set 2 up" }).click();
  await page.getByRole("button", { name: "Add exercise" }).click();
  await page.getByLabel("Exercise 2 name").fill("Bench");
  await page.getByRole("button", { name: "Move Bench up" }).click();
  await page.getByRole("button", { name: "Save template" }).click();
  await expect(page.getByRole("heading", { name: "Strength A" })).toBeVisible();
  await expect(page.getByText("Bench")).toBeVisible();
  await expect(page.getByText("Squat")).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await page.reload();
  await page.getByRole("button", { name: "Edit template" }).click();
  await expect(page.getByLabel("Exercise 1 name")).toHaveValue("Bench");
  await expect(page.getByLabel("Exercise 2 set 2 load")).toHaveValue("100.500");
  await expectNoHorizontalOverflow(page);
  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w5-template-editor-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }

  await page.getByLabel("Exercise 2 set 2 load").fill("100.1234");
  await page.getByRole("button", { name: "Save template" }).click();
  await expect(page.getByRole("alert")).toContainText("plain decimal string");
  await expect(page.getByLabel("Exercise 2 set 2 load")).toHaveValue("100.1234");
  await page.getByLabel("Exercise 2 set 2 load").fill("102.250");
  await page.getByLabel("Exercise 2 set 2 reps").fill("6");
  await page.getByLabel("Exercise 2 set 2 unit").selectOption("lb");
  await page.getByLabel("Exercise 2 set 2 basis").selectOption("per_hand");
  await page.getByRole("button", { name: "Move Squat up" }).click();
  await page.getByRole("button", { name: "Save template" }).click();
  await expect(page.getByRole("heading", { name: "Strength A" })).toBeVisible();
  const exercises = page.locator(".exercise-summary li");
  await expect(exercises.nth(0)).toContainText("Squat");
  await expect(exercises.nth(1)).toContainText("Bench");

  await page.getByRole("button", { name: "Edit template" }).click();
  await page.getByLabel("Template name").fill("Discarded name");
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("heading", { name: "Strength A" })).toBeVisible();
  await expectNoHorizontalOverflow(page);

  await page.getByRole("link", { name: "All templates" }).click();
  await page.getByRole("link", { name: "New template" }).click();
  await page.getByLabel("Template name").fill("Easy ride");
  await page.getByLabel("Activity type").selectOption("ride");
  await page.getByLabel("Duration in minutes (optional)").fill("45");
  await page.getByLabel("Distance (optional)").fill("12.250");
  await page.getByLabel("Distance unit").selectOption("mi");
  await page.getByRole("button", { name: "Save template" }).click();
  await expect(page.getByRole("heading", { name: "Easy ride" })).toBeVisible();
  await expect(page.getByText("45 min · 12.250 mi")).toBeVisible();
  await page.reload();
  await expect(page.getByText("45 min · 12.250 mi")).toBeVisible();
  await page.getByRole("button", { name: "Edit template" }).click();
  await expect(page.getByLabel("Duration in minutes (optional)")).toHaveValue("45");
  await expect(page.getByLabel("Distance (optional)")).toHaveValue("12.250");
  await expect(page.getByLabel("Distance unit")).toHaveValue("mi");
  await page.getByRole("button", { name: "Cancel" }).click();
  await expectNoHorizontalOverflow(page);
  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w5-template-detail-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }
  await page.getByRole("link", { name: "All templates" }).click();
  await expect(page.getByRole("link", { name: "Strength A" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Easy ride" })).toBeVisible();
  await expectNoHorizontalOverflow(page);

  await page.getByRole("link", { name: "Strength A" }).click();
  await page.getByRole("button", { name: "Archive template" }).click();
  await expect(page.getByText("Archived", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "All templates" }).click();
  await expect(page.getByRole("link", { name: "Strength A" })).toHaveCount(0);
  await page.getByLabel("Include archived templates").check();
  await expect(page.getByRole("link", { name: "Strength A" })).toBeVisible();
  await expectNoHorizontalOverflow(page);

  if (process.env.KOACH_SCREENSHOT_DIR) {
    await page.screenshot({
      path: `${process.env.KOACH_SCREENSHOT_DIR}/koach-w5-templates-${testInfo.project.name}.png`,
      fullPage: true,
    });
  }
});
