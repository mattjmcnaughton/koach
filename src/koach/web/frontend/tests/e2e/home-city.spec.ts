import { type Browser, type Locator, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// You › Profile › Home city (T65, R4 TDD 9), against T63's fake Open-Meteo
// (tests/e2e/fake_open_meteo.py): "Brooklyn" finds seven places, of which Koach
// shows five; "Nowhere" finds none; "Outage" is the provider failing. Synthetic
// data only.

const zone = "America/New_York";

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

async function freshUser(browser: Browser): Promise<Page> {
  const user = `home-${test.info().project.name}`;
  const first = await newPage(browser);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  const erased = await first.request.post("/api/delete-all-my-data", {
    headers: { Origin: new URL(first.url()).origin },
  });
  expect(erased.ok()).toBe(true);
  await first.close();
  const page = await newPage(browser);
  // Koach never asks for the device's location (R4 TDD 6.2): every way of asking
  // is counted, and the test ends by checking the count is 0.
  await page.addInitScript(() => {
    const asked = () => {
      (window as unknown as { locationAsks: number }).locationAsks += 1;
    };
    (window as unknown as { locationAsks: number }).locationAsks = 0;
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition: asked, watchPosition: asked },
    });
    const query = navigator.permissions.query.bind(navigator.permissions);
    navigator.permissions.query = (descriptor) => {
      if (descriptor.name === "geolocation") asked();
      return query(descriptor);
    };
  });
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  const zoned = await page.request.patch("/api/profile", {
    data: { time_zone: zone, units: "us" },
    headers: { Origin: new URL(page.url()).origin },
  });
  expect(zoned.ok()).toBe(true);
  return page;
}

async function shot(page: Page, name: string, locator: Locator) {
  await page.evaluate(() => document.fonts.ready);
  await locator.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

/** Every button, link and field inside `scope` is at least 44 points tall and wide. */
// A control's hit area: its box, grown to 44 × 44 where tap-44 extends it (design.md).
const hitArea = (el: Element) => {
  const box = el.getBoundingClientRect();
  const grown = el.classList.contains("tap-44") ? 44 : 0;
  return { width: Math.max(box.width, grown), height: Math.max(box.height, grown) };
};

async function expectTapTargets(scope: Locator) {
  const controls = scope.locator("button, a, input");
  const count = await controls.count();
  expect(count).toBeGreaterThan(0);
  for (let i = 0; i < count; i++) {
    const label = await controls.nth(i).evaluate((el) => el.outerHTML.slice(0, 80));
    expect(await controls.nth(i).boundingBox(), label).not.toBeNull();
    const box = await controls.nth(i).evaluate(hitArea);
    expect(box.height, label).toBeGreaterThanOrEqual(44);
    expect(box.width, label).toBeGreaterThanOrEqual(44);
  }
}

async function homePlace(page: Page) {
  return (await (await page.request.get("/api/profile")).json()).home_place;
}

test("the home city is searched, chosen, shown and removed", async ({ browser }) => {
  const page = await freshUser(browser);
  await page.goto("/you");
  await page.getByRole("link", { name: /Profile/ }).click();
  const profile = page.getByRole("region", { name: "Profile" });
  const row = profile.getByRole("button", { name: /^Home city/ });
  await expect(row).toContainText("Not set");
  await expectTapTargets(profile);
  await shot(page, "home-city-not-set", row);

  // Searching: the answer is held until the state has been captured.
  let release = () => {};
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/places?*", async (route) => {
    await held;
    await route.continue();
  });
  await row.click();
  const sheet = page.getByRole("dialog", { name: "Home city" });
  await expect(
    sheet.getByText("Koach sends only this city to Open-Meteo, for forecasts."),
  ).toBeVisible();
  const field = sheet.getByLabel("Search for your city");
  await field.fill("Brooklyn");
  await expect(sheet.getByText("Searching for “Brooklyn”…")).toBeVisible();
  await shot(page, "home-city-searching", sheet);
  // Released, the route passes every later search straight through.
  release();

  // Results: five of the provider's seven, each with its area, and the attribution.
  const places = sheet.getByRole("list", { name: "Places" });
  await expect(places.getByRole("button")).toHaveCount(5);
  await expect(places.getByRole("button").first()).toContainText("New York, United States");
  await expect(sheet.getByRole("link", { name: "Place data by Open-Meteo.com" })).toHaveAttribute(
    "href",
    "https://open-meteo.com/",
  );
  await expectTapTargets(sheet);
  await shot(page, "home-city-results", sheet);

  await field.fill("Nowhere");
  await expect(sheet.getByText("No places match “Nowhere”.")).toBeVisible();
  await shot(page, "home-city-no-results", sheet);

  // Provider unavailable: through the real route, and the text stays (NFR-3).
  await field.fill("Outage");
  await expect(sheet.getByRole("alert")).toContainText("couldn't reach the place search");
  await expect(field).toHaveValue("Outage");
  await shot(page, "home-city-unavailable", sheet);

  // Saved: the server takes the coordinates from its own search.
  await field.fill("Brooklyn");
  await places.getByRole("button", { name: /New York, United States/ }).click();
  await expect(sheet).toBeHidden();
  await expect(row).toContainText("Brooklyn, New York, United States");
  expect(await homePlace(page)).toEqual({
    id: 5110302,
    name: "Brooklyn",
    area: "New York, United States",
  });
  await shot(page, "home-city-saved", row);

  // The processors list names Open-Meteo and what it gets.
  await page.goto("/you/data");
  const processors = page.getByRole("region", { name: "Where your data goes" });
  await expect(processors.getByText("Open-Meteo", { exact: true })).toBeVisible();
  await expect(processors.getByText("Your home city only, for forecasts.")).toBeVisible();
  await shot(page, "home-city-processors", processors);
  await page.goto("/you/profile");

  // Remove asks once; Keep it changes nothing, then Remove clears. A draft in
  // the profile form outlives the home city's save.
  await profile.getByRole("radio", { name: /Metric/ }).check();
  await row.click();
  await expectTapTargets(sheet);
  await sheet.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(sheet.getByText(/Remove Brooklyn, New York, United States\?/)).toBeVisible();
  await shot(page, "home-city-remove", sheet);
  await sheet.getByRole("button", { name: "Keep it" }).click();
  expect(await homePlace(page)).not.toBeNull();
  await sheet.getByRole("button", { name: "Remove", exact: true }).click();
  await sheet.getByRole("button", { name: "Remove home city" }).click();
  await expect(sheet).toBeHidden();
  await expect(row).toContainText("Not set");
  expect(await homePlace(page)).toBeNull();
  await expect(profile.getByRole("radio", { name: /Metric/ })).toBeChecked();
  await expect(profile.getByRole("button", { name: "Save" })).toBeEnabled();
  expect(
    await page.evaluate(() => (window as unknown as { locationAsks: number }).locationAsks),
  ).toBe(0);
});
