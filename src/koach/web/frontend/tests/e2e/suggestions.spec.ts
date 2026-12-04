import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// A progression suggestion (T51, TDD R2 7) against the real backend with the
// stub model. Recording a strength session through the app's own route starts
// a suggestion Turn nobody asked for; the stub takes its cues ("[stub-reply]",
// "[stub-calls]") from the person's Instructions, since that Turn has no
// prompt of the person's. Synthetic data only.

const zone = "America/New_York";
const DAY = 86_400_000;
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);
const RULE = "add 5 lb when every working set hits its reps";
const REPLY = `Following your rule "${RULE}": next week's Upper A goes up 5 lb.`;

const origin = (page: Page) => ({ Origin: new URL(page.url()).origin });

async function api(page: Page, method: "post" | "put" | "patch", path: string, data: object) {
  const response = await page.request[method](path, { data, headers: origin(page) });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

async function freshUser(browser: Browser): Promise<Page> {
  const user = `suggest-${test.info().project.name}`;
  const context = { storageState: { cookies: [], origins: [] }, timezoneId: zone, locale: "en-US" };
  const first = await browser.newPage(context);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  expect(
    (await first.request.post("/api/delete-all-my-data", { headers: origin(first) })).ok(),
  ).toBe(true);
  await first.close();
  const page = await browser.newPage(context);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  return page;
}

const sets = (load: string) =>
  Array.from({ length: 3 }, () => ({
    reps_min: 5,
    reps_max: 5,
    load: { value: load, unit: "lb" },
  }));

test("a recorded strength session is followed by Koach's suggestion, which applies", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  const library = (await (await page.request.get("/api/exercises")).json()).exercises;
  const bench = library.find((e: { name: string }) => e.name === "Bench press").id;
  const template = await api(page, "post", "/api/templates", {
    id: crypto.randomUUID(),
    name: "Upper A",
    activity_type: "strength",
    exercises: [{ exercise_id: bench, sets: sets("135") }],
  });
  const next = await api(page, "post", "/api/planned-workouts", {
    id: crypto.randomUUID(),
    local_date: plus(today, 7),
    template_id: template.id,
  });
  await api(page, "put", "/api/progression-rules", {
    id: crypto.randomUUID(),
    scope: { activity_type: "strength" },
    text: RULE,
  });
  const offer = {
    title: "Next Upper A",
    writes: [
      {
        tool: "revise_planned_workout",
        arguments: {
          plan_item_id: next.id,
          exercises: [{ exercise_id: bench, sets: sets("140") }],
        },
      },
    ],
  };
  const instructions = await (await page.request.get("/api/agent/instructions")).json();
  await api(page, "put", "/api/agent/instructions", {
    text: `[stub-reply] ${REPLY}\n[stub-calls] ${JSON.stringify([{ tool: "offer_changes", args: offer }])}`,
    expected_revision: instructions.revision,
  });

  await api(page, "post", "/api/training-sessions", {
    id: crypto.randomUUID(),
    local_date: today,
    activity_type: "strength",
    sets: [{ exercise_id: bench, set_type: "working", reps: 5 }],
  });
  // The suggestion runs in the background; Today's line shows once it opened its offer.
  await expect
    .poll(
      async () => (await (await page.request.get("/api/offers?status=open")).json()).offers.length,
    )
    .toBe(1);
  await page.reload();
  await page.getByRole("button", { name: "Koach has an offer" }).click();
  const sheet = page.getByRole("dialog", { name: "Koach" });
  const ringed = sheet.getByRole("listitem", { name: "Koach's offer" });
  await expect(ringed.getByText(REPLY)).toBeVisible();
  const card = ringed.getByRole("article", { name: /^Offer: / });
  await expect(card).toContainText("Upper A");
  // Nobody wrote to Koach: the suggestion is the only Turn.
  await expect(sheet.locator("li[data-turn=person]")).toHaveCount(0);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-suggestion-card.png`),
    animations: "disabled",
  });

  await card.getByRole("button", { name: "Change workout" }).click();
  await expect(card.getByText(/^Applied /)).toBeVisible();
  const revised = await (await page.request.get(`/api/plan-items/${next.id}`)).json();
  // 140 lb is 63.5 kg.
  expect(
    revised.workout.exercises[0].sets.map((s: { load_kg: string }) => Number(s.load_kg).toFixed(1)),
  ).toEqual(["63.5", "63.5", "63.5"]);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-suggestion-applied.png`),
    animations: "disabled",
  });
  await page.close();
});
