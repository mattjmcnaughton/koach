import { type APIRequestContext, type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";
import { koachOpener } from "./koach";

// External agents' offers on screen (T60, R3 TDD 6.6 and 9): offers stored
// through /mcp by an API key named "Claude", against the real backend, with
// the stub model for the built-in agent's offer. Synthetic data only.

const zone = "America/New_York";
const DAY = 86_400_000;
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());
const plus = (iso: string, days: number) =>
  new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-mcp-offers-${name}.png`),
    animations: "disabled",
  });
}

const origin = (page: Page) => ({ Origin: new URL(page.url()).origin });

async function api(page: Page, method: "post" | "put" | "patch", path: string, data: object) {
  const response = await page.request[method](path, { data, headers: origin(page) });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

const newPage = (browser: Browser) =>
  browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });

// Each run starts its synthetic User from nothing, in Ask first.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `mcp-offers-${test.info().project.name}`;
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
  // Claude's own mode, apart from the built-in agent's (T80).
  await api(page, "put", "/api/agent-mode/external", { external_agent_mode: "ask_first" });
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

async function close(page: Page) {
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await page.close();
}

/** An external agent with its own key, calling tools over /mcp. */
async function claude(page: Page, request: APIRequestContext) {
  const key = await api(page, "post", "/api/api-keys", {
    id: crypto.randomUUID(),
    name: "Claude",
  });
  let id = 0;
  return async (name: string, args: object) => {
    const called = await request.post(`${new URL(page.url()).origin}/mcp`, {
      headers: {
        Authorization: `Bearer ${key.key}`,
        Accept: "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-06-18",
      },
      data: { jsonrpc: "2.0", id: ++id, method: "tools/call", params: { name, arguments: args } },
    });
    expect(called.ok(), await called.text()).toBe(true);
    const result = (await called.json()).result;
    expect(result.isError, JSON.stringify(result)).toBe(false);
    return result.structuredContent;
  };
}

/** Claude's own conversation, from the list one tap from the bar (T81). */
async function openClaudes(page: Page) {
  await koachOpener(page).click();
  const sheet = page.getByRole("dialog", { name: "Koach" });
  await sheet.getByRole("button", { name: "Chats", exact: true }).click();
  await sheet
    .getByRole("button", { name: /^Claude/ })
    .first()
    .click();
  await expect(sheet.getByText("Loading the conversation…")).toBeHidden();
  return sheet;
}

/** Send the built-in agent a Turn whose stub drafts these calls into an offer. */
async function koachOffers(page: Page, words: string, calls: object[]) {
  const response = await page.request.post("/api/conversation/turns", {
    data: {
      id: crypto.randomUUID(),
      text: `${words} [stub-calls] ${JSON.stringify(calls)}`,
    },
    headers: { ...origin(page), Accept: "text/event-stream" },
  });
  expect(response.ok(), await response.text()).toBe(true);
  expect(await response.text()).toContain('"type":"done"');
}

test("Claude's one write in Ask first is a card it names, and Record drink records it as Claude's", async ({
  browser,
  request,
}) => {
  const page = await freshUser(browser);
  const call = await claude(page, request);
  const offered = await call("record_drink", {
    id: crypto.randomUUID(),
    local_date: today,
    local_time: "07:10:00",
    what: "Coffee with oat milk",
  });
  expect(offered.offered).toBe(true);

  // Today names the agent of the newest open offer, still with no count (Q4).
  await page.reload();
  const claudeLine = page.getByRole("button", { name: "Claude has an offer" });
  await expect(claudeLine).toBeVisible();
  await shot(page, "today-claude");

  // The line opens the conversation at Claude's Turn, ringed, with its one-write card.
  await claudeLine.click();
  const sheet = page.getByRole("dialog", { name: "Koach" });
  await expect(sheet.locator("header")).toContainText("Agent mode: Ask first");
  const turn = sheet.getByRole("listitem", { name: "Claude's offer" });
  await expect(turn).toBeInViewport();
  await expect(turn).toContainText("Claude · external agent");
  const card = turn.getByRole("article", { name: /^Offer: / });
  await expect(card.getByRole("button", { name: "Record drink" })).toBeVisible();
  await expect(card.getByRole("button", { name: "Not now" })).toBeVisible();
  await shot(page, "one-write-card");

  // With the built-in agent's offer too, Today's line counts them and opens the
  // Open offers filter (T81).
  await sheet.getByRole("button", { name: "Close" }).click();
  await koachOffers(page, "Rest tomorrow?", [
    { tool: "plan_rest", args: { local_date: plus(today, 1) } },
  ]);
  await page.reload();
  await expect(page.getByRole("button", { name: "2 open offers" })).toBeVisible();
  await expect(page.getByRole("button", { name: /has an offer$/ })).toHaveCount(0);
  await shot(page, "today-koach");

  // Record drink on Claude's card records the drink with Claude's name (LOG-2).
  const opened = await openClaudes(page);
  const claudeCard = opened
    .locator("li[data-turn=agent]", { hasText: "Claude · external agent" })
    .getByRole("article", { name: /^Offer: / });
  await claudeCard.getByRole("button", { name: "Record drink" }).click();
  await expect(claudeCard.getByText(/^Applied [A-Z][a-z]{2} \d{1,2}$/)).toBeVisible();
  await expect
    .poll(async () => {
      const found = await page.request.get(`/api/entries?from=${today}&to=${today}`);
      return (await found.json()).entries.map((e: { agent_name: string | null }) => e.agent_name);
    })
    .toEqual(["Claude"]);
  await opened.getByRole("button", { name: "Close" }).click();
  const drink = page.getByRole("button", { name: /Coffee with oat milk/ });
  await expect(drink).toContainText("Claude");
  await close(page);
});

test("Claude's summary sits under its plain-text message, and Revoke closes it", async ({
  browser,
  request,
}) => {
  const page = await freshUser(browser);
  const call = await claude(page, request);
  const message =
    "Your week looked heavy, so I'd [open Koach now](https://example.test/phish) and" +
    " <b>rest</b> twice <img src=x onerror=alert(1)> before Saturday's run.";
  const offer = await call("offer_changes", {
    id: crypto.randomUUID(),
    title: "An easier week, as https://example.test/plan says",
    message,
    writes: [
      { tool: "plan_rest", arguments: { id: crypto.randomUUID(), local_date: plus(today, 1) } },
      { tool: "plan_rest", arguments: { id: crypto.randomUUID(), local_date: plus(today, 3) } },
      {
        tool: "plan_workout",
        arguments: {
          id: crypto.randomUUID(),
          local_date: plus(today, 5),
          name: "Easy run",
          activity_type: "run",
        },
      },
    ],
  });
  expect(offer.status).toBe("open");
  // And one write the person turns down, before Claude is revoked.
  await call("plan_rest", { id: crypto.randomUUID(), local_date: plus(today, 6) });

  await page.reload();
  const sheet = await openClaudes(page);
  const turn = sheet.locator("li[data-turn=agent]", { hasText: "Claude · external agent" });
  // The message and the title are plain text: no link, no markup, every
  // character as written (Q3, R3 TDD 6.3).
  await expect(turn.getByText(message, { exact: true })).toBeVisible();
  await expect(turn.locator("a, b, img")).toHaveCount(0);
  const card = turn.getByRole("article", { name: /^Offer: An easier week/ });
  await expect(card.getByText("An easier week, as https://example.test/plan says")).toBeVisible();
  await expect(card.getByRole("listitem")).toHaveCount(3);
  await expect(card.getByText("1 workout · 2 rest days")).toBeVisible();
  await expect(card.getByRole("button", { name: "Apply" })).toBeVisible();
  // Under the message, as the built-in agent's card sits under its reply.
  const [said, carded] = await Promise.all([
    turn.getByText(message, { exact: true }).boundingBox(),
    card.boundingBox(),
  ]);
  expect(carded?.y ?? 0).toBeGreaterThan((said?.y ?? 0) + (said?.height ?? 0) - 1);
  await card.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await shot(page, "summary-under-message");

  const declined = sheet
    .locator("li[data-turn=agent]", { hasText: "Claude · external agent" })
    .getByRole("article", { name: /^Offer: Rest day on / });
  await declined.getByRole("button", { name: "Not now" }).click();
  await expect(declined.getByText("You said not now", { exact: true })).toBeVisible();

  // Revoking Claude's key in You closes its open offer (Q10).
  await sheet.getByRole("button", { name: "Close" }).click();
  await page.goto("/you/agents");
  await page.getByRole("button", { name: "Revoke Claude's key" }).click();
  const confirm = page.getByRole("dialog", { name: "Revoke Claude's key?" });
  await confirm.getByRole("button", { name: "Revoke" }).click();
  await expect(confirm).toBeHidden();
  await expect
    .poll(async () => (await (await page.request.get("/api/offers?status=open")).json()).offers)
    .toEqual([]);

  await page.goto("/today");
  await expect(page.getByRole("button", { name: /has an offer$/ })).toHaveCount(0);
  const reopened = await openClaudes(page);
  const claudes = reopened.locator("li[data-turn=agent]", { hasText: "Claude · external agent" });
  const closed = claudes.getByRole("article", { name: /^Offer: An easier week/ });
  await expect(closed.getByText("Closed: Claude was disconnected")).toBeVisible();
  await expect(closed.getByRole("button", { name: /Apply|Not now/ })).toHaveCount(0);
  // The person's own Not now still reads as theirs.
  const turnedDown = claudes.getByRole("article", { name: /^Offer: Rest day on / });
  await expect(turnedDown.getByText("You said not now", { exact: true })).toBeVisible();
  await expect(turnedDown.getByText(/disconnected/)).toHaveCount(0);
  await closed.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await shot(page, "closed-disconnected");
  await close(page);
});

test("You's Ask first is Koach's own, and connected agents' mode is on their screen", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await page.goto("/you");
  const agent = page.getByRole("region", { name: "Agent" });
  await expect(agent.getByRole("radio", { name: /Ask first/ })).toBeChecked();
  await expect(agent.getByText("Koach offers every change for you to apply.")).toBeVisible();
  await expect(agent).toContainText("External agents have their own mode, on their screen");
  // T80: connected agents have their own mode, set here to Ask first too.
  await page.goto("/you/agents");
  const external = page.getByRole("group", { name: "External agents' mode" });
  await expect(external.getByRole("radio", { name: /Ask first/ })).toBeChecked();
  await expect(
    external.getByText("External agents offer every change for you to apply here."),
  ).toBeVisible();
  await close(page);
});
