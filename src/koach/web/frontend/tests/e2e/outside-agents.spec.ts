import { type APIRequestContext, type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";
import { koachOpener } from "./koach";
import { openSystems } from "./season";

// Outside agents' own mode (T80, ADR 0020): set in You › External agents, apart
// from Koach's own agent's. In Apply directly, Claude over /mcp sets up a
// season with ordinary creates that appear at once; Ask first makes a card;
// Read only refuses; Instructions stay an offer. Synthetic data only, through
// the real backend; no model runs.

const zone = "America/New_York";
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-outside-agents-${name}.png`),
    animations: "disabled",
  });
}

const origin = (page: Page) => ({ Origin: new URL(page.url()).origin });

async function api(page: Page, method: "post" | "put" | "patch", path: string, data: object) {
  const response = await page.request[method](path, { data, headers: origin(page) });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

// E2E_VIDEO records the phone run, for the ticket's video.
const newPage = async (browser: Browser) => {
  const video = process.env.E2E_VIDEO && test.info().project.name === "phone";
  const context = await browser.newContext({
    ...test.info().project.use,
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
    recordVideo: video
      ? { dir: test.info().outputPath("video"), size: { width: 390, height: 844 } }
      : undefined,
  });
  return context.newPage();
};

async function freshUser(browser: Browser): Promise<Page> {
  const user = `outside-agents-${test.info().project.name}`;
  const first = await newPage(browser);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  expect(
    (await first.request.post("/api/delete-all-my-data", { headers: origin(first) })).ok(),
  ).toBe(true);
  await first.context().close();
  const page = await newPage(browser);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "metric" });
  return page;
}

/** Claude with its own key, calling tools over /mcp; returns each call's result. */
async function claude(page: Page, request: APIRequestContext) {
  const key = await api(page, "post", "/api/api-keys", { id: crypto.randomUUID(), name: "Claude" });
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
    return (await called.json()).result;
  };
}

async function externalMode(page: Page) {
  await page.goto("/you/agents");
  const mode = page.getByRole("group", { name: "External agents' mode" });
  await expect(mode).toBeVisible();
  return mode;
}

test("Claude applies directly in its own mode, offers in Ask first, and is refused in Read only", async ({
  browser,
  request,
}) => {
  const page = await freshUser(browser);

  // Koach's own agent asks first; External agents keep Apply directly, the default.
  await page.goto("/you");
  const agent = page.getByRole("region", { name: "Agent" });
  await agent.getByRole("radio", { name: /Ask first/ }).check();
  await expect(agent.getByRole("radio", { name: /Ask first/ })).toBeChecked();
  await shot(page, "you-agent-ask-first");
  let mode = await externalMode(page);
  await expect(mode.getByRole("radio", { name: /Apply directly/ })).toBeChecked();
  await expect(mode).toContainText("Changes to your Instructions and skills are always offered");
  await shot(page, "external-apply-directly");

  // Claude sets up a season with ordinary creates: each exists at once.
  const call = await claude(page, request);
  const ok = async (name: string, args: object) => {
    const result = await call(name, args);
    expect(result.isError, JSON.stringify(result)).toBe(false);
    expect(result.structuredContent.offered).toBeUndefined();
    return result.structuredContent;
  };
  const season = crypto.randomUUID();
  await ok("create_season", { id: season, name: "Winter base", starts_on: today });
  await ok("make_season_current", { season_id: season });
  const goal = (title: string, threshold: string, unit: string, system: string) =>
    ok("add_goal", {
      id: crypto.randomUUID(),
      season_id: season,
      title,
      kind: "reach",
      reads: "goal_values",
      direction: "at_most",
      threshold,
      unit,
      started_on: today,
      first_system: { id: crypto.randomUUID(), title: system },
    });
  const waist = await goal("Waist at most 86 cm", "86", "cm", "Walk after dinner");
  await goal("Weigh at most 80 kg", "80", "kg", "Cook at home on weekdays");
  await ok("add_habit", {
    id: crypto.randomUUID(),
    system_id: waist.system.id,
    title: "Stretched",
    started_on: today,
    period: "day",
    measure: "check_in",
  });
  await ok("record_entry", {
    id: crypto.randomUUID(),
    kind: "steps",
    local_date: today,
    value: "9400",
    unit: "count",
  });

  await page.goto("/season");
  await openSystems(page);
  await expect(page.getByText("Waist at most 86 cm").first()).toBeVisible();
  await expect(page.getByText("Weigh at most 80 kg").first()).toBeVisible();
  await expect(page.getByText("Walk after dinner").first()).toBeVisible();
  await shot(page, "season-set-up-by-claude");

  // Instructions stay an offer, even in Apply directly.
  const instructions = await call("edit_instructions", {
    text: "Synthetic: keep replies short.",
    expected_revision: 0,
  });
  expect(instructions.structuredContent.offered).toBe(true);
  expect(instructions.structuredContent.note).toContain("waiting in Koach");

  // Claude's conversation shows Claude's mode, not Koach's, and the one card.
  await page.goto("/today");
  await koachOpener(page).click();
  const sheet = page.getByRole("dialog", { name: "Koach" });
  await sheet.getByRole("button", { name: "Chats", exact: true }).click();
  await sheet
    .getByRole("button", { name: /^Claude/ })
    .first()
    .click();
  await expect(sheet.getByText("Loading the conversation…")).toBeHidden();
  await expect(sheet.locator("header")).toContainText("Agent mode: Apply directly");
  await expect(sheet.getByRole("article", { name: /^Offer: / })).toHaveCount(1);
  await shot(page, "claude-conversation");
  await sheet.getByRole("button", { name: "Close" }).click();

  // Ask first: Claude's next write is a card, and nothing is recorded.
  mode = await externalMode(page);
  await mode.getByRole("radio", { name: /Ask first/ }).check();
  await expect(mode.getByRole("radio", { name: /Ask first/ })).toBeChecked();
  await shot(page, "external-ask-first");
  const offered = await call("record_drink", {
    id: crypto.randomUUID(),
    local_date: today,
    local_time: "07:10:00",
    what: "Coffee with oat milk",
  });
  expect(offered.structuredContent.offered).toBe(true);
  const open = await (await page.request.get("/api/offers?status=open")).json();
  expect(open.offers).toHaveLength(2);

  // Read only: refused with the named error.
  mode = await externalMode(page);
  await mode.getByRole("radio", { name: /Read only/ }).check();
  await expect(mode.getByRole("radio", { name: /Read only/ })).toBeChecked();
  const refused = await call("record_entry", {
    id: crypto.randomUUID(),
    kind: "steps",
    local_date: today,
    value: "100",
    unit: "count",
  });
  expect(refused.isError).toBe(true);
  expect(refused.content[0].text).toMatch(/^agent_mode_read_only:/);
  await shot(page, "external-read-only");

  // Koach's own agent kept its mode throughout.
  const modes = await (await page.request.get("/api/agent-mode")).json();
  expect(modes).toEqual({ agent_mode: "ask_first", external_agent_mode: "read_only" });
  await page.context().close();
});
