import { type Browser, type Locator, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";
import { koachOpener } from "./koach";
import { routeOnce } from "./routes";

// Offer cards, Today's offer line and Ask first (T41, TDD R2 9) against the
// real backend with the stub model. A prompt with "[stub-calls]" and a JSON
// list makes the stub call those tools, so in Ask first each write is drafted
// into the Turn's real offer. Synthetic data only.

const zone = "America/New_York";
const DAY = 86_400_000;
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);

async function shot(page: Page, name: string, at?: Locator) {
  await page.evaluate(() => document.fonts.ready);
  if (at) await at.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-offers-${name}.png`),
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

// Each run starts its synthetic User from nothing, in Ask first.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `offers-${test.info().project.name}`;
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
  // The stub's marker is the test's, not the person's words: screenshots show the words.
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

/** Close a page with Apply's refetches still in flight through the route above. */
async function close(page: Page) {
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await page.close();
}

type Call = { tool: string; args: object };
const prompt = (words: string, calls: Call[]) =>
  calls.length ? `${words} [stub-calls] ${JSON.stringify(calls)}` : words;

/** Send a Turn through the API and wait for its stream to end: the offer is then open. */
async function sendTurn(page: Page, words: string, calls: Call[]) {
  const response = await page.request.post("/api/conversation/turns", {
    data: { id: crypto.randomUUID(), text: prompt(words, calls) },
    headers: { ...origin(page), Accept: "text/event-stream" },
  });
  expect(response.ok(), await response.text()).toBe(true);
  expect(await response.text()).toContain('"type":"done"');
}

const rest = (days: number): Call => ({
  tool: "plan_rest",
  args: { local_date: plus(today, days) },
});
const workout = (days: number): Call => ({
  tool: "plan_workout",
  args: { local_date: plus(today, days), name: "Easy run", activity_type: "run" },
});

async function openConversation(page: Page) {
  await koachOpener(page).click();
  const sheet = page.getByRole("dialog", { name: "Koach" });
  await expect(sheet.getByText("Loading the conversation…")).toBeHidden();
  return sheet;
}

const openOffers = async (page: Page) =>
  (await (await page.request.get("/api/offers?status=open")).json()).offers.length;

test("a one-line offer drafted in Ask first applies with Add rest day, and Today's line opens it", async ({
  browser,
}) => {
  const page = await freshUser(browser);

  // Typed in the composer: the card shows under the reply once the Turn is done.
  const sheet = await openConversation(page);
  await expect(sheet.locator("header")).toContainText("Agent mode: Ask first");
  await sheet
    .getByRole("textbox", { name: "Message Koach" })
    .fill(prompt("Rest tomorrow?", [rest(1)]));
  await sheet.getByRole("button", { name: "Send" }).click();
  const card = sheet.getByRole("article", { name: "Offer: Rest day tomorrow" });
  await expect(card).toBeVisible();
  await expect(card.getByRole("button", { name: "Add rest day" })).toBeVisible();
  await expect(card.getByRole("button", { name: "Not now" })).toBeVisible();
  // Nothing is planned until the person says yes (constitution 2.1).
  const planned = async () =>
    (
      await (
        await page.request.get(`/api/plan-items?from=${plus(today, 1)}&to=${plus(today, 1)}`)
      ).json()
    ).plan_items.length;
  expect(await planned()).toBe(0);
  // 26 more exchanges put the offer's Turn past the 50 the sheet loads first.
  for (let i = 0; i < 26; i++) await sendTurn(page, `Steps today, check ${i + 1}`, []);
  await page.reload();

  // Today's line, with no count, opens the conversation at that offer, ringed.
  const line = page.getByRole("button", { name: "Koach has an offer" });
  await expect(line).toBeVisible();
  await shot(page, "today-line", line);
  await line.click();
  const opened = page.getByRole("dialog", { name: "Koach" });
  const ringed = opened.getByRole("listitem", { name: "Koach's offer" });
  await expect(ringed).toBeInViewport();
  await expect(ringed.getByRole("article", { name: "Offer: Rest day tomorrow" })).toBeVisible();
  // Read from before the latest Turns, with the newest further down, out of view.
  await expect(opened.getByText("Later messages")).toBeVisible();
  await expect(opened.locator("li[data-turn=agent]").last()).not.toBeInViewport();
  await shot(page, "one-line-card");

  await ringed.getByRole("button", { name: "Add rest day" }).click();
  await expect(ringed.getByText(/^Applied [A-Z][a-z]{2} \d{1,2}$/)).toBeVisible();
  await expect(ringed.getByRole("button", { name: "Add rest day" })).toHaveCount(0);
  await expect.poll(planned).toBe(1);
  await shot(page, "applied-inset");

  await opened.getByRole("button", { name: "Close" }).click();
  await expect(page.getByRole("button", { name: "Koach has an offer" })).toBeHidden();
  await close(page);
});

test("a summary of 10 lines shows 8, then all, with its count", async ({ browser }) => {
  const page = await freshUser(browser);
  const calls = [...Array.from({ length: 9 }, (_, i) => workout(i + 2)), rest(1)];
  await sendTurn(page, "Plan my next two weeks", calls);
  await page.goto("/today");
  const sheet = await openConversation(page);
  const card = sheet.getByRole("article", { name: /^Offer: Changes from Koach/ });
  await expect(card.getByRole("listitem")).toHaveCount(8);
  await expect(card.getByText("9 workouts · 1 rest day")).toBeVisible();
  await expect(card.getByText("Nothing changes until you apply.")).toBeVisible();
  await shot(page, "summary-card", card);
  await card.getByRole("button", { name: "Show all 10 lines" }).click();
  await expect(card.getByRole("listitem")).toHaveCount(10);
  await expect(card.getByRole("button", { name: "Apply" })).toBeVisible();
  await shot(page, "summary-card-all", card);

  // Not now recedes to an inset; nothing else changes.
  await card.getByRole("button", { name: "Not now" }).click();
  await expect(card.getByText("You said not now", { exact: true })).toBeVisible();
  await expect(card.getByRole("button", { name: "Apply" })).toHaveCount(0);
  await expect.poll(() => openOffers(page)).toBe(0);
  await shot(page, "not-now-inset", card);
  await close(page);
});

test("an Apply that fails on the network keeps the card open, and a refused one says why", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  // A planned rest the person made, then an offer to remove it.
  const item = await api(page, "post", "/api/planned-rest", {
    id: crypto.randomUUID(),
    local_date: today,
  });
  const itemId = item.id;
  await sendTurn(page, "Clear today's rest", [
    { tool: "remove_plan_item", args: { plan_item_id: itemId } },
  ]);
  await page.goto("/today");
  const sheet = await openConversation(page);
  const card = sheet.getByRole("article", { name: /^Offer: / }).last();

  await routeOnce(page, "**/api/offers/*/apply", (route) => route.abort("internetdisconnected"));
  await card.getByRole("button", { name: "Remove plan item" }).click();
  await expect(card.getByRole("alert")).toHaveText("That didn't reach Koach. Nothing changed yet.");
  await expect(card.getByRole("button", { name: "Apply again" })).toBeVisible();
  await expect(card.getByRole("button", { name: "Not now" })).toBeVisible();
  await shot(page, "apply-failed", card);

  // Recorded since it was offered: applying is refused whole, and the card says which line.
  await api(page, "put", `/api/plan-items/${itemId}/outcome`, { outcome: "done" });
  await card.getByRole("button", { name: "Apply again" }).click();
  await expect(card).toContainText(
    "Nothing was applied. “Remove planned rest today” was refused. It has an outcome now, and" +
      " recorded plans are never changed. Ask again for a fresh offer.",
  );
  await expect(card.getByRole("button", { name: /Apply|Remove/ })).toHaveCount(0);
  await shot(page, "refused-inset", card);
  await close(page);
});

// The cards show the server's lines whatever the tool, including R2's newer
// writes: off days and training maxes, set and cleared.
test("off days and training maxes show as the server writes them, counted", async ({ browser }) => {
  const page = await freshUser(browser);
  const squat = crypto.randomUUID();
  await api(page, "post", "/api/exercises", {
    id: squat,
    name: "Tempo squat",
    load_convention: "total",
    unit: "lb",
  });
  await sendTurn(page, "Deload, and take two days off", [
    { tool: "set_off_day", args: { on_date: plus(today, 3) } },
    { tool: "set_off_day", args: { on_date: plus(today, 4) } },
    {
      tool: "set_training_max",
      args: { exercise_id: squat, effective_from: today, load: { value: 215, unit: "lb" } },
    },
  ]);
  await page.goto("/today");
  const sheet = await openConversation(page);
  const card = sheet.getByRole("article", { name: /^Offer: Changes from Koach/ });
  await expect(card.getByRole("listitem")).toHaveCount(3);
  await expect(card.getByText("1 training max · 2 off days")).toBeVisible();
  await expect(card.getByRole("listitem").nth(2)).toContainText("Tempo squat");
  await shot(page, "r2-writes-card", card);
  await card.getByRole("button", { name: "Apply" }).click();
  await expect(card.getByText(/^Applied /)).toBeVisible();
  await close(page);
});

test("clearing an off day and a training max shows as two lines to apply", async ({ browser }) => {
  const page = await freshUser(browser);
  const squat = crypto.randomUUID();
  await api(page, "post", "/api/exercises", {
    id: squat,
    name: "Pause squat",
    load_convention: "total",
    unit: "lb",
  });
  // The person's own, so the offer has something to clear.
  await api(page, "put", `/api/off-days/${plus(today, 2)}`, {});
  await api(page, "put", `/api/exercises/${squat}/training-maxes/${today}`, {
    load: { value: "215", unit: "lb" },
  });
  await sendTurn(page, "Back to normal", [
    { tool: "clear_off_day", args: { on_date: plus(today, 2) } },
    { tool: "clear_training_max", args: { exercise_id: squat, effective_from: today } },
  ]);
  await page.goto("/today");
  const sheet = await openConversation(page);
  const card = sheet.getByRole("article", { name: /^Offer: Changes from Koach/ });
  await expect(card.getByRole("listitem")).toHaveCount(2);
  await expect(card.getByText("1 training max · 1 off day")).toBeVisible();
  await expect(card.getByRole("listitem").nth(1)).toContainText("Remove the training max");
  await shot(page, "r2-clears-card", card);
  await card.getByRole("button", { name: "Apply" }).click();
  await expect(card.getByText(/^Applied /)).toBeVisible();
  await close(page);
});

test("You lists three agent modes, and Ask first shows in plum under the name", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await api(page, "put", "/api/agent-mode", { agent_mode: "apply_directly" });
  await page.goto("/you");
  const agent = page.getByRole("region", { name: "Agent" });
  await expect(agent.getByRole("radio")).toHaveCount(3);
  await agent.getByRole("radio", { name: /Ask first/ }).check();
  await expect
    .poll(async () => (await (await page.request.get("/api/agent-mode")).json()).agent_mode)
    .toBe("ask_first");
  await shot(page, "you-modes", agent);
  const sheet = await openConversation(page);
  const pill = sheet.locator("header span", { hasText: "Agent mode: Ask first" });
  await expect(pill).toBeVisible();
  await expect(pill).toHaveClass(/text-plum/);
  await shot(page, "ask-first-pill");
  await close(page);
});
