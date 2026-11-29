import { type Page, expect, test } from "@playwright/test";

// External agents' keys at phone and desktop sizes (T21), against the real API
// with a synthetic User. Each test revokes what it creates.

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-api-keys-${name}.png`),
    fullPage: true,
  });
}

test("You links to external agents, where a key is shown once and revoked", async ({ page }) => {
  const name = `Synthetic agent ${test.info().project.name}`;
  await page.goto("/you");
  const row = page.getByRole("link", { name: /External agents/ });
  await expect(row).toBeVisible();
  await shot(page, "you");
  await row.click();
  await expect(page).toHaveURL(/\/you\/agents$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("External agents");
  await expect(page.getByRole("heading", { name: "Connected" })).toBeVisible();
  await shot(page, "list");

  await page.getByLabel("Agent's name").fill(name);
  await page.getByRole("button", { name: "Create key" }).click();
  const key = page.getByLabel("API key");
  await expect(key).toBeVisible();
  await expect(key).not.toHaveText("");
  await expect(page.getByText("can't show it again")).toBeVisible();
  // The key's text is masked in the screenshot: it works until revoked.
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-api-keys-shown-once.png`),
    fullPage: true,
    mask: [key],
  });
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByLabel("API key")).toHaveCount(0);

  const revoke = page.getByRole("button", { name: `Revoke ${name}'s key` });
  await expect(revoke).toBeVisible();
  await revoke.click();
  // Revoking asks first, in a sheet.
  await page
    .getByRole("dialog", { name: `Revoke ${name}'s key?` })
    .getByRole("button", { name: "Revoke" })
    .click();
  await expect(revoke).toHaveCount(0);
  await expect(page.getByText(/^Key · revoked /).first()).toBeVisible();
  await shot(page, "revoked");
});

test("every tap target on the agents screen is at least 44 × 44 px", async ({ page }) => {
  await page.goto("/you/agents");
  await expect(page.getByRole("heading", { name: "Connected" })).toBeVisible();
  for (const target of await page.locator("main a, main button, main input").all()) {
    const box = await target.boundingBox();
    expect(box?.height ?? 0, await target.evaluate((el) => el.outerHTML)).toBeGreaterThanOrEqual(
      44,
    );
    expect(box?.width ?? 0).toBeGreaterThanOrEqual(44);
  }
});
