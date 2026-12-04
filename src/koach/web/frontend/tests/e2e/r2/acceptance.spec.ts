import { type Browser, type Locator, type Page, expect, test } from "@playwright/test";
import { signInAs } from "../keycloak";
import { koachOpener } from "../koach";

// R2 acceptance (T55, TDD R2 10 and 12): the PRD's exit criterion with the
// stub model. In Ask first the person asks Koach for a program, applies its
// offer, records the week's first strength session with sets, and applies the
// progression suggestion that follows; the next planned workout then reads the
// new targets. "[stub-calls]" in a prompt scripts the stub's tool calls, one
// list per model request, "$created.N" naming what an earlier call created;
// the suggestion Turn takes its cues from the person's Instructions, as in
// suggestions.spec.ts. Synthetic data only.

const zone = "America/New_York";
const DAY = 86_400_000;
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);
// 1 = Monday, as program slots count weekdays.
const weekday = ((new Date(`${today}T00:00:00Z`).getUTCDay() + 6) % 7) + 1;
const long = (iso: string) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    weekday: "long",
    month: "short",
    day: "numeric",
  });
const RULE = "add 5 lb when every working set hits its reps";
const SUGGESTION = `Following your rule "${RULE}": next week's Upper A goes up 5 lb.`;

const origin = (page: Page) => ({ Origin: new URL(page.url()).origin });

async function api(page: Page, method: "post" | "put" | "patch", path: string, data: object) {
  const response = await page.request[method](path, { data, headers: origin(page) });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

async function shot(page: Page, name: string, at?: Locator) {
  await page.evaluate(() => document.fonts.ready);
  if (at) await at.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-r2-${name}.png`),
    animations: "disabled",
  });
}

const newPage = (browser: Browser) =>
  browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });

// Each run starts its synthetic User from nothing, in Ask first.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `r2-${test.info().project.name}`;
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
  await api(page, "put", "/api/agent-mode", { agent_mode: "ask_first" });
  // Screenshots show the person's words, not the stub's script.
  await page.route(/\/api\/conversations(\/[^/?]+)?(\?|$)/, async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const body = await response.json();
    // One conversation's Turns and title, or the list's titles and previews (T81).
    const cut = (text: string) => text.replace(/\s*\[stub-calls\][\s\S]*$/, "");
    for (const turn of body.turns ?? []) if (turn.text) turn.text = cut(turn.text);
    if (body.title) body.title = cut(body.title);
    for (const row of body.conversations ?? []) {
      row.title = cut(row.title);
      if (row.preview?.text) row.preview.text = cut(row.preview.text);
    }
    await route.fulfill({ response, json: body });
  });
  return page;
}

const loadsKg = async (page: Page, date: string) => {
  const found = await page.request.get(`/api/plan-items?from=${date}&to=${date}`);
  const [item] = (await found.json()).plan_items;
  return item.workout.exercises[0].sets.map((s: { load_kg: string }) =>
    Number(s.load_kg).toFixed(1),
  );
};

test("a program Koach offered runs, and the progression suggestion after its first session applies", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  const library = (await (await page.request.get("/api/exercises")).json()).exercises;
  const bench = library.find((e: { name: string }) => e.name === "Bench press").id;
  await api(page, "put", "/api/progression-rules", {
    id: crypto.randomUUID(),
    scope: { activity_type: "strength" },
    text: RULE,
  });

  // The person asks for a program; Koach drafts a template, the program and its
  // start from today, one call after another, into one offer.
  const sets = (load: string) =>
    Array.from({ length: 3 }, () => ({
      reps_min: 5,
      reps_max: 5,
      load: { value: load, unit: "lb" },
    }));
  const rounds = [
    [
      {
        tool: "create_template",
        args: {
          name: "Upper A",
          activity_type: "strength",
          exercises: [{ exercise_id: bench, sets: sets("135") }],
        },
      },
    ],
    [
      {
        tool: "create_program",
        args: {
          name: "Strength block",
          weeks: 4,
          slots: [1, 2, 3, 4].map((week) => ({ week, weekday, template_id: "$created.0" })),
        },
      },
    ],
    [{ tool: "start_program", args: { program_id: "$created.1", starts_on: today } }],
  ];
  const words = "Make me a 4-week strength program, starting today";
  const script = rounds.map((calls) => ` [stub-calls] ${JSON.stringify(calls)}`).join("");
  await koachOpener(page).click();
  const sheet = page.getByRole("dialog", { name: "Koach" });
  await expect(sheet.getByText("Loading the conversation…")).toBeHidden();
  await expect(sheet.locator("header")).toContainText("Agent mode: Ask first");
  await sheet.getByRole("textbox", { name: "Message Koach" }).fill(`${words}${script}`);
  await sheet.getByRole("button", { name: "Send" }).click();

  const card = sheet.getByRole("article", { name: /^Offer: / });
  await expect(card).toBeVisible();
  await expect(card).toContainText("Template “Upper A”");
  await expect(card).toContainText("Program “Strength block”");
  await expect(card).toContainText(/Start “Strength block” .*: 4 workouts/);
  await expect(card.getByText("Nothing changes until you apply.")).toBeVisible();
  // Nothing is planned until the person applies (constitution 2.1).
  const planned = async () =>
    (await (await page.request.get(`/api/plan-items?from=${today}&to=${plus(today, 27)}`)).json())
      .plan_items.length;
  expect(await planned()).toBe(0);
  await shot(page, "program-offer", card);

  await card.getByRole("button", { name: "Apply" }).click();
  await expect(card.getByText(/^Applied [A-Z][a-z]{2} \d{1,2}$/)).toBeVisible();
  await shot(page, "program-applied", card);
  await expect.poll(planned).toBe(4);
  const items = (
    await (await page.request.get(`/api/plan-items?from=${today}&to=${plus(today, 27)}`)).json()
  ).plan_items;
  expect(
    items.map((i: { local_date: string; workout: { program: { week: number } } }) => [
      i.local_date,
      i.workout.program.week,
    ]),
  ).toEqual([0, 1, 2, 3].map((w) => [plus(today, 7 * w), w + 1]));
  await sheet.getByRole("button", { name: "Close" }).click();

  // The suggestion Turn's script: the next Upper A, 5 lb up (Q9 default).
  const offer = {
    title: "Next Upper A",
    writes: [
      {
        tool: "revise_planned_workout",
        arguments: {
          plan_item_id: items[1].id,
          exercises: [{ exercise_id: bench, sets: sets("140") }],
        },
      },
    ],
  };
  const instructions = await (await page.request.get("/api/agent/instructions")).json();
  await api(page, "put", "/api/agent/instructions", {
    text: `[stub-reply] ${SUGGESTION}\n[stub-calls] ${JSON.stringify([{ tool: "offer_changes", args: offer }])}`,
    expected_revision: instructions.revision,
  });

  // The week's first strength session, with its sets, fulfils today's workout.
  await api(page, "post", "/api/training-sessions", {
    id: crypto.randomUUID(),
    local_date: today,
    activity_type: "strength",
    fulfils: items[0].id,
    sets: Array.from({ length: 3 }, () => ({
      exercise_id: bench,
      set_type: "working",
      reps: 5,
      load: { value: "135", unit: "lb" },
    })),
  });
  const openOffers = async () =>
    (await (await page.request.get("/api/offers?status=open")).json()).offers.length;
  await expect.poll(openOffers).toBe(1);
  await page.reload();
  const line = page.getByRole("button", { name: "Koach has an offer" });
  await expect(line).toBeVisible();
  await shot(page, "today-offer-line", line);

  await line.click();
  const opened = page.getByRole("dialog", { name: "Koach" });
  const ringed = opened.getByRole("listitem", { name: "Koach's offer" });
  await expect(ringed.getByText(SUGGESTION)).toBeVisible();
  const suggestion = ringed.getByRole("article", { name: /^Offer: / });
  // The line names the change in values, not only the field it touches.
  await expect(suggestion).toContainText(/^Change “Upper A” .*: “Bench press” 135 → 140 lb/);
  await shot(page, "suggestion-offer", suggestion);
  // Still 135 lb until the person says yes. 135 lb is 61.2 kg, 140 lb 63.5 kg.
  expect(await loadsKg(page, plus(today, 7))).toEqual(["61.2", "61.2", "61.2"]);
  await suggestion.getByRole("button", { name: "Change workout" }).click();
  await expect(suggestion.getByText(/^Applied /)).toBeVisible();
  await shot(page, "suggestion-applied", suggestion);

  // The next planned workout reads the new targets; the one after it does not.
  expect(await loadsKg(page, plus(today, 7))).toEqual(["63.5", "63.5", "63.5"]);
  expect(await loadsKg(page, plus(today, 14))).toEqual(["61.2", "61.2", "61.2"]);
  await opened.getByRole("button", { name: "Close" }).click();
  await page.getByRole("link", { name: "Week" }).first().click();
  await page.getByRole("button", { name: "Next week" }).click();
  await page
    .getByRole("region", { name: /^Days, / })
    .getByRole("button", { name: `Upper A, ${long(plus(today, 7))}` })
    .click();
  const next = page.getByRole("dialog", { name: "Upper A" });
  await expect(next).toContainText("Strength block · week 2");
  await expect(next).toContainText("140 lb");
  await shot(page, "next-workout");
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await page.close();
});
