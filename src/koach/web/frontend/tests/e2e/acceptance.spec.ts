import { type Browser, type Locator, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// R1 acceptance (T27, PRD R1 exit criterion, NFR-1, NFR-2): from opening the
// app, the person records a usual meal from its chip, a planned workout's
// outcome with Done, and today's steps, each in at most three taps. Synthetic
// data only; the clock is pinned to 08:00 so the usual breakfast chip shows.

const zone = "America/New_York";
const DAY = 86_400_000;
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);

/** Today at `hour`:00 on the profile's clock, found by asking Intl, so DST never matters. */
function at(hour: number): Date {
  for (let utc = 0; utc < 48; utc++) {
    const t = new Date(Date.parse(`${today}T00:00:00Z`) + utc * 3_600_000);
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: zone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "numeric",
      hourCycle: "h23",
    }).formatToParts(t);
    const get = (type: string) => parts.find((p) => p.type === type)?.value;
    if (`${get("year")}-${get("month")}-${get("day")}` === today && Number(get("hour")) === hour)
      return t;
  }
  throw new Error(`no ${hour}:00 on ${today}`);
}

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

// Each run starts its synthetic User from nothing.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `accept-${test.info().project.name}`;
  const first = await newPage(browser);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  const erased = await first.request.post("/api/delete-all-my-data", {
    headers: { Origin: new URL(first.url()).origin },
  });
  expect(erased.ok()).toBe(true);
  await first.close();
  const page = await newPage(browser);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  return page;
}

async function api(page: Page, method: "post" | "patch" | "get", path: string, data?: object) {
  const origin = new URL(page.url()).origin;
  const response = await page.request[method](path, { data, headers: { Origin: origin } });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

/** Taps `target` until `responded`, counting the tap and timing the response. */
async function tap(taps: number[], target: Locator, responded: () => Promise<boolean>) {
  // The clock starts at the tap: the screen loading before it is not the tap's response.
  await expect(target).toBeEnabled();
  const started = Date.now();
  await target.click();
  // Checked every 10 ms. expect's own retries back off to 500 ms apart, which
  // added up to half a second to a response that had already happened.
  await expect.poll(responded, { intervals: [10] }).toBe(true);
  const took = Date.now() - started;
  // NFR-2's target is one second; locally it is a regression guard, not a phone measure.
  expect(took, `${String(target)} took ${took} ms`).toBeLessThan(1000);
  taps[taps.length - 1] += 1;
}

async function openApp(page: Page, taps: number[]) {
  taps.push(0);
  await page.goto("/");
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Today");
}

test("R1: a usual meal, a planned workout's Done and today's steps, each in three taps or fewer", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const oats = await api(page, "post", "/api/usual-meals", {
    id: crypto.randomUUID(),
    name: "Oats and berries",
    portions: [{ food: "Rolled oats", calories: "300", protein: "10", labels: ["whole_grain"] }],
  });
  // Recorded at breakfast before, so it is the usual breakfast.
  for (const days of [1, 2])
    await api(page, "post", "/api/meals", {
      id: crypto.randomUUID(),
      local_date: plus(today, -days),
      local_time: "07:30:00",
      usual_meal_id: oats.id,
    });
  await api(page, "post", "/api/planned-workouts", {
    id: crypto.randomUUID(),
    local_date: today,
    name: "Easy run",
    activity_type: "run",
  });
  await page.clock.setFixedTime(at(8));

  const taps: number[] = [];
  const log = page.getByRole("region", { name: "Today's log" });

  // A usual meal from its chip: one tap.
  await openApp(page, taps);
  await tap(
    taps,
    page.getByRole("button", { name: "Record your usual breakfast, Oats and berries" }),
    () => log.getByRole("button", { name: /^Oats and berries/ }).isVisible(),
  );

  // A planned workout done as planned: one tap, then Finish (T73).
  await openApp(page, taps);
  const plan = page.getByRole("region", { name: "Today's plan" });
  await tap(
    taps,
    plan
      .getByRole("article", { name: "Easy run" })
      .getByRole("button", { name: "Done as planned" }),
    () => page.getByRole("dialog", { name: "Finish Easy run" }).isVisible(),
  );

  // Today's steps: + Add, Steps, then Save, with the number typed between.
  await openApp(page, taps);
  const sheet = page.getByRole("dialog", { name: "Steps" });
  await tap(taps, log.getByRole("button", { name: "Add", exact: true }), () =>
    page.getByRole("dialog", { name: "Add to today" }).isVisible(),
  );
  await tap(
    taps,
    page.getByRole("dialog", { name: "Add to today" }).getByRole("button", { name: "Steps" }),
    () => sheet.isVisible(),
  );
  await sheet.getByLabel("Steps").fill("8,400");
  await tap(
    taps,
    sheet.getByRole("button", { name: "Save" }),
    async () =>
      (await sheet.count()) === 0 && ((await log.textContent()) ?? "").includes("8,400 steps"),
  );

  expect(taps).toEqual([1, 1, 3]);
  for (const count of taps) expect(count).toBeLessThanOrEqual(3);

  // Each was recorded once, by the person.
  const { entries } = await api(page, "get", `/api/entries?from=${today}&to=${today}`);
  const kinds = entries.map((e: { kind: string }) => e.kind).sort();
  expect(kinds).toEqual(["meal", "measurement", "training_session"]);
  for (const e of entries) expect(e.source).toBe("person");
  const { plan_items } = await api(page, "get", `/api/plan-items?from=${today}&to=${today}`);
  expect(plan_items).toHaveLength(1);
  expect(plan_items[0].outcome?.outcome).toBe("done");
  await page.close();
});
