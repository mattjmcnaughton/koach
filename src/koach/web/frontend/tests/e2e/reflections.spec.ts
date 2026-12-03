import { type Browser, type Locator, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// Reflections and the four extra nutrients on screen (T46, LOG-6, FOOD-2,
// UI-6, UI-10) against the real backend with the stub model. A prompt with
// "[stub-calls]" makes the stub record a meal with an estimate, as an agent
// would. Synthetic data only; dates are relative to today in the profile's zone.

const zone = "America/New_York";
const DAY = 86_400_000;
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);
const monday = plus(today, -((new Date(`${today}T00:00:00Z`).getUTCDay() + 6) % 7));

const NOTE = [
  "Slow start after a short night, but the lunchtime walk by the river helped a lot.",
  "Legs still a little heavy from Thursday's squats; the stretching before bed eased them.",
  "Work was busy in the afternoon and I noticed my shoulders creeping up, so I stepped",
  "away for ten minutes and made tea. Dinner was the lentil bowl again, which I enjoyed.",
  "Tomorrow: lights out by ten thirty, and an easy run if the knee is happy in the morning.",
].join(" ");

/** The instant at `hour`:00 today on the profile's clock. */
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

async function shot(page: Page, name: string, at?: Locator) {
  await page.evaluate(() => document.fonts.ready);
  if (at) await at.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-reflections-${name}.png`),
    animations: "disabled",
  });
}

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

const origin = (page: Page) => ({ Origin: new URL(page.url()).origin });

async function api(page: Page, method: "post" | "put" | "patch", path: string, data: object) {
  const response = await page.request[method](path, { data, headers: origin(page) });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

// Each run starts its synthetic User from nothing.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `reflect-${test.info().project.name}`;
  const first = await newPage(browser);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  expect(
    (await first.request.post("/api/delete-all-my-data", { headers: origin(first) })).ok(),
  ).toBe(true);
  await first.close();
  const page = await newPage(browser);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  return page;
}

const reflect = (page: Page, local_date: string, fields: object) =>
  api(page, "post", "/api/reflections", { id: crypto.randomUUID(), local_date, ...fields });

test('"How was today?" from 18:00 records a reflection with ratings and a long note', async ({
  browser,
}) => {
  const page = await freshUser(browser);
  const chips = page.getByRole("group", { name: "Quick add" });

  // 17:00 is not evening yet.
  await page.clock.setFixedTime(at(17));
  await page.goto("/today");
  await expect(chips.getByRole("button")).toHaveText(["Add steps"]);

  await page.clock.setFixedTime(at(18));
  await page.reload();
  await expect(chips.getByRole("button")).toHaveText(["Add steps", "How was today?"]);
  await shot(page, "chip");

  await chips.getByRole("button", { name: "How was today?" }).click();
  const sheet = page.getByRole("dialog", { name: "How was today?" });
  await expect(sheet.getByRole("textbox", { name: "Time" })).toHaveValue("18:00");
  for (const name of ["Energy 4", "Mood 3", "Soreness 2", "Stress 4", "Sleep quality 2"]) {
    await sheet.getByRole("button", { name, exact: true }).click();
  }
  // A second tap clears a rating to unknown, and another picks again.
  await sheet.getByRole("button", { name: "Mood 3", exact: true }).click();
  await expect(sheet.getByRole("button", { name: "Mood 3", exact: true })).toHaveAttribute(
    "aria-pressed",
    "false",
  );
  await sheet.getByRole("button", { name: "Mood 4", exact: true }).click();
  await sheet.getByRole("textbox", { name: "Note" }).fill(NOTE);
  await shot(page, "form");
  await shot(page, "form-note", sheet.getByRole("textbox", { name: "Note" }));

  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();
  // Recorded today, so the chip goes.
  await expect(chips.getByRole("button")).toHaveText(["Add steps"]);
  const log = page.getByRole("region", { name: "Today's log" });
  const row = log.getByRole("button", { name: /^Reflection / });
  await expect(row).toContainText("Energy 4 · Mood 4 · Soreness 2 · Stress 4 · Sleep 2");

  // Opened again, it reads back whole; clearing a rating saves it as unknown.
  await row.click();
  const edit = page.getByRole("dialog", { name: "Reflection" });
  await expect(edit.getByRole("textbox", { name: "Note" })).toHaveValue(NOTE);
  await edit.getByRole("button", { name: "Stress 4", exact: true }).click();
  await edit.getByRole("button", { name: "Save" }).click();
  await expect(edit).toBeHidden();
  await expect(row).toContainText("Energy 4 · Mood 4 · Soreness 2 · Sleep 2");
  await page.close();
});

test("Earlier filtered to Reflections shows only reflections", async ({ browser }) => {
  const page = await freshUser(browser);
  // The week before this one: two reflections, a meal and steps.
  await reflect(page, plus(monday, -2), {
    local_time: "21:30:00",
    energy: 4,
    mood: 4,
    sleep_quality: 3,
  });
  await reflect(page, plus(monday, -4), { local_time: "20:45:00", soreness: 3, note: NOTE });
  await api(page, "post", "/api/meals", {
    id: crypto.randomUUID(),
    local_date: plus(monday, -3),
    local_time: "12:30:00",
    description: "Lentil bowl",
    totals: { calories: "640", protein: "32" },
  });
  await api(page, "post", "/api/measurements", {
    id: crypto.randomUUID(),
    kind: "steps",
    local_date: plus(monday, -2),
    local_time: null,
    value: { value: "9200", unit: "count" },
  });

  await page.goto("/week");
  const earlier = page.getByRole("region", { name: "Earlier" });
  const week = earlier.locator(`[data-earlier-week="${plus(monday, -7)}"]`);
  await expect(week).toContainText("Lentil bowl");
  await expect(week).toContainText("Steps");

  const filters = earlier.getByRole("group", { name: "Filter Earlier" });
  await expect(filters.getByRole("button")).toHaveText([
    "Everything",
    "Training",
    "Meals",
    "Drinks",
    "Reflections",
    "Measurements",
    "Plans",
  ]);
  await filters.getByRole("button", { name: "Reflections" }).click();
  await expect(filters.getByRole("button", { name: "Reflections" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(week.getByRole("button")).toHaveCount(2);
  await expect(week.getByRole("button").first()).toContainText("Energy 4 · Mood 4 · Sleep 3");
  await expect(week.getByRole("button").nth(1)).toContainText("Soreness 3");
  await expect(week).not.toContainText("Lentil bowl");
  await expect(week).not.toContainText("Steps");
  await shot(page, "earlier", filters);
  await page.close();
});

test("a portion with the four extra nutrients, sodium estimated by Koach", async ({ browser }) => {
  const page = await freshUser(browser);
  await api(page, "put", "/api/agent-mode", { agent_mode: "apply_directly" });
  const calls = [
    {
      tool: "record_meal",
      args: {
        local_date: today,
        local_time: "12:30:00",
        description: "Lentil bowl",
        portions: [
          {
            food: "Lentil and rice bowl",
            amount: "one bowl",
            calories: "640",
            protein: "32",
            carbs: "88",
            fat: "14",
            fibre_g: "18",
            sugar_g: "6",
            saturated_fat_g: "2.5",
            sodium_mg: "780",
            labels: ["legume", "whole_grain"],
            estimated: ["sodium_mg"],
          },
        ],
      },
    },
  ];
  const response = await page.request.post("/api/conversation/turns", {
    data: {
      id: crypto.randomUUID(),
      text: `Lunch was the lentil bowl [stub-calls] ${JSON.stringify(calls)}`,
    },
    headers: { ...origin(page), Accept: "text/event-stream" },
  });
  expect(response.ok(), await response.text()).toBe(true);
  expect(await response.text()).toContain('"type":"done"');

  await page.goto("/today");
  await page
    .getByRole("region", { name: "Today's log" })
    .getByRole("button", { name: /Lentil bowl/ })
    .click();
  const sheet = page.getByRole("dialog", { name: "Edit meal" });
  const portion = sheet.getByRole("group", { name: "Portion 1" });
  // A saved portion folds its nutrients under its summary line (mock 2).
  await portion.getByRole("button", { expanded: false }).click();
  for (const [label, value] of [
    ["Fibre", "18"],
    ["Sugar", "6"],
    ["Saturated fat", "2.5"],
    ["Sodium", "780"],
  ]) {
    await expect(
      portion.getByRole("textbox", { name: `${label} in Lentil and rice bowl` }),
    ).toHaveValue(value);
  }
  // Only sodium is Koach's estimate, so only its label carries ≈.
  await expect(portion.getByText("≈ Sodium (mg)")).toBeVisible();
  await expect(portion.getByText("Fibre (g)", { exact: true })).toBeVisible();
  await expect(portion.getByText("≈ Fibre (g)")).toHaveCount(0);
  await shot(
    page,
    "portion",
    portion.getByRole("textbox", { name: "Sodium in Lentil and rice bowl" }),
  );

  // Typing the person's own number clears the mark.
  await portion.getByRole("textbox", { name: "Sodium in Lentil and rice bowl" }).fill("720");
  await expect(portion.getByText("≈ Sodium (mg)")).toHaveCount(0);
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();
  const meal = await (await page.request.get(`/api/entries?from=${today}&to=${today}`)).json();
  const saved = meal.entries.find((e: { meal: unknown }) => e.meal).meal.portions[0];
  expect(saved.sodium_mg).toMatch(/^720/);
  expect(saved.estimated).not.toContain("sodium_mg");
  await page.close();
});
