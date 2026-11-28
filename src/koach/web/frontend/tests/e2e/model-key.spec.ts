import { type Page, expect, test } from "@playwright/test";

// The key screen at phone and desktop sizes (T19a). The no-key state is the real
// API; the other states answer /api/model-key in the browser, so no test ever
// sends a key to OpenRouter.

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-model-key-${name}.png`),
    fullPage: true,
  });
}

function answer(page: Page, handle: (method: string) => { status: number; body: unknown }) {
  return page.route("**/api/model-key", (route) => {
    const { status, body } = handle(route.request().method());
    return route.fulfill({ status, json: body });
  });
}

const own = { source: "own", hint: "ab12", limit_usd: null, limit_reset: null };
const provisioned = {
  source: "provisioned",
  hint: "wxyz",
  limit_usd: "10.00",
  limit_reset: "monthly",
};
const none = { source: null, hint: null, limit_usd: null, limit_reset: null };

test("You links to the key screen, which starts with no key", async ({ page }) => {
  await page.goto("/you");
  const row = page.getByRole("link", { name: /Model key/ });
  await expect(row).toContainText("Not added yet");
  await row.click();
  await expect(page).toHaveURL(/\/you\/model-key$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Model key");
  await expect(page.getByRole("heading", { name: "No key yet" })).toBeVisible();
  // The You tab stays current on its sub-screen.
  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav.getByRole("link", { name: "You" })).toHaveAttribute("aria-current", "page");
  await shot(page, "none");
  await page.getByRole("link", { name: "You", exact: true }).first().click();
  await expect(page).toHaveURL(/\/you$/);
});

test("a refused key stays in the field with the reason", async ({ page }) => {
  await answer(page, (method) =>
    method === "PUT"
      ? {
          status: 422,
          body: {
            error: {
              code: "model_key_rejected",
              message: "OpenRouter didn't accept this key.",
              details: [],
            },
          },
        }
      : { status: 200, body: none },
  );
  await page.goto("/you/model-key");
  const field = page.getByLabel("OpenRouter key");
  await field.fill("sk-or-synthtypo");
  await page.getByRole("button", { name: "Save key" }).click();
  await expect(page.getByRole("alert")).toHaveText("OpenRouter didn't accept this key.");
  await expect(field).toHaveValue("sk-or-synthtypo");
  await shot(page, "refused");
});

test("an own key shows its last four and can be replaced or removed", async ({ page }) => {
  let current: unknown = own;
  await answer(page, (method) => {
    if (method === "DELETE") current = none;
    return { status: 200, body: current };
  });
  await page.goto("/you/model-key");
  await expect(page.getByRole("heading", { name: "Your own key" })).toBeVisible();
  await expect(page.getByText("ending in")).toBeAttached();
  await expect(page.getByRole("heading", { name: "Use another key" })).toBeVisible();
  await shot(page, "own");
  await page.getByRole("button", { name: "Remove key" }).click();
  await expect(page.getByRole("heading", { name: "No key yet" })).toBeVisible();
});

test("a provisioned key shows its limit and no way to change it", async ({ page }) => {
  await answer(page, () => ({ status: 200, body: provisioned }));
  await page.goto("/you");
  await expect(page.getByRole("link", { name: /Model key/ })).toContainText(
    "Provided by Koach, ending in wxyz",
  );
  await page.goto("/you/model-key");
  await expect(page.getByRole("heading", { name: "Koach provides your key" })).toBeVisible();
  await expect(page.getByText("Up to $10 a month, then the agent pauses.")).toBeVisible();
  await expect(page.getByLabel("OpenRouter key")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Remove key" })).toHaveCount(0);
  await shot(page, "provisioned");
});

test("every tap target on the key screen is at least 44 × 44 px", async ({ page }) => {
  await answer(page, () => ({ status: 200, body: own }));
  await page.goto("/you/model-key");
  await expect(page.getByRole("heading", { name: "Your own key" })).toBeVisible();
  for (const target of await page.locator("main a, main button, main input").all()) {
    const box = await target.boundingBox();
    expect(box?.height ?? 0, await target.evaluate((el) => el.outerHTML)).toBeGreaterThanOrEqual(
      44,
    );
    expect(box?.width ?? 0).toBeGreaterThanOrEqual(44);
  }
});
