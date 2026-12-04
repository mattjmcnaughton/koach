import { type Browser, type Locator, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";
import { koachOpener } from "./koach";

// The Instructions interview and drafting a skill with Koach (T52, TDD R2 6.6,
// Q12 default) against the real backend with the stub model. A prompt with
// "[stub-calls]" and a JSON list makes the stub call those tools; Instructions
// and skill writes are offers in every mode, so in Apply directly they are
// drafted, and the card shows the drafted Markdown through SafeText.
// Synthetic data only.

const zone = "America/New_York";

async function shot(page: Page, name: string, at?: Locator) {
  await page.evaluate(() => document.fonts.ready);
  if (at) await at.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-interview-${name}.png`),
    animations: "disabled",
  });
}

const origin = (page: Page) => ({ Origin: new URL(page.url()).origin });

// Each run starts its synthetic User from nothing, in Apply directly.
async function freshUser(browser: Browser): Promise<Page> {
  const user = `interview-${test.info().project.name}`;
  const options = {
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  };
  const first = await browser.newPage(options);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  expect(
    (await first.request.post("/api/delete-all-my-data", { headers: origin(first) })).ok(),
  ).toBe(true);
  await first.close();
  const page = await browser.newPage(options);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  const mode = await page.request.put("/api/agent-mode", {
    headers: origin(page),
    data: { agent_mode: "apply_directly" },
  });
  expect(mode.ok()).toBe(true);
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

const prompt = (words: string, tool: string, args: object) =>
  `${words} [stub-calls] ${JSON.stringify([{ tool, args }])}`;

async function say(sheet: Locator, text: string) {
  await sheet.getByRole("textbox", { name: "Message Koach" }).fill(text);
  await sheet.getByRole("button", { name: "Send" }).click();
}

// Ten lines, one with HTML and one with a javascript: link, so SafeText's
// rendering shows: both stay literal text.
const DRAFT = [
  "# How I like to work",
  "",
  "- Short replies, one idea each",
  "- Kilograms for lifts, kilometres for runs",
  "- Ask before changing my plan",
  "- <b>Never</b> shame a missed day",
  "- Morning check-ins only",
  "- [My notes](javascript:alert(1))",
  "- Celebrate streaks quietly",
  "- Remind me to stretch after runs",
].join("\n");

test("the interview starts from Instructions and ends in an offer of the whole draft", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await page.goto("/you/instructions");
  await page.getByRole("button", { name: "Interview me" }).click();

  const sheet = page.getByRole("dialog", { name: "Koach" });
  await expect(sheet.getByText("Instructions interview")).toBeVisible();
  // The starting Turn is sent for the person, and the stub answers it.
  // In the log: the chat's title in the header becomes this same first message.
  await expect(
    sheet
      .getByRole("list", { name: "Conversation with Koach" })
      .getByText("Interview me about how you should work with me."),
  ).toBeVisible();
  await expect(
    sheet.getByRole("list", { name: "Conversation with Koach" }).getByText(/Stub reply/),
  ).toBeVisible();
  await shot(page, "interview-started");

  // An answer carries the interview on; this one ends with the draft offered.
  await say(
    sheet,
    prompt("Short replies, please.", "edit_instructions", { text: DRAFT, expected_revision: 0 }),
  );
  const card = sheet.getByRole("article", {
    name: "Offer: Replace your Instructions with the text below (10 lines)",
  });
  await expect(card).toBeVisible();
  await expect(sheet.getByText("[stub-calls]")).toHaveCount(0);
  // The offer ends the interview: later messages are ordinary ones.
  await expect(sheet.getByText("Instructions interview")).toBeHidden();
  const drafted = card.locator("[data-drafted]");
  await expect(drafted).toContainText("# How I like to work");
  await expect(drafted).toContainText("- Ask before changing my plan");
  await expect(drafted).not.toContainText("Celebrate streaks quietly");
  await expect(
    drafted.getByText("<b>Never</b> shame a missed day", { exact: false }),
  ).toBeVisible();
  await expect(drafted.locator("b")).toHaveCount(0);
  await expect(drafted.locator("a")).toHaveCount(0);
  await shot(page, "instructions-card", card);

  await card.getByRole("button", { name: "Show all 10 lines" }).click();
  await expect(drafted).toContainText("Remind me to stretch after runs");
  // Nothing is saved before Apply.
  expect((await (await page.request.get("/api/agent/instructions")).json()).revision).toBe(0);

  await card.getByRole("button", { name: "Save Instructions" }).click();
  await expect(card.getByText(/^Applied/)).toBeVisible();
  const saved = await (await page.request.get("/api/agent/instructions")).json();
  expect([saved.text, saved.revision]).toEqual([DRAFT, 1]);
  await close(page);
});

test("Draft with Koach in a new skill's form offers the skill with its name and when to use", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await page.goto("/you/skills");
  await page.getByRole("button", { name: "New skill" }).click();
  await page.getByRole("button", { name: "Draft with Koach" }).click();

  const sheet = page.getByRole("dialog", { name: "Koach" });
  await expect(sheet.getByText("Drafting a skill")).toBeVisible();
  await expect(
    sheet.getByRole("list", { name: "Conversation with Koach" }).getByText(/Stub reply/),
  ).toBeVisible();
  await say(
    sheet,
    prompt("For weeks away from the gym.", "create_skill", {
      name: "Travel week",
      when_to_use: "When I'm training away from home",
      instructions: "- Bodyweight moves only\n- 30 minutes at most\n- Keep the usual rest days",
    }),
  );
  const card = sheet.getByRole("article", { name: "Offer: New skill “Travel week”" });
  await expect(card).toBeVisible();
  const drafted = card.locator("[data-drafted]");
  await expect(drafted).toContainText("Travel week");
  await expect(drafted).toContainText("When I'm training away from home");
  await expect(drafted).toContainText("- 30 minutes at most");
  await shot(page, "skill-card", card);

  // Applied, it is the person's skill like any other.
  await card.getByRole("button", { name: "Create skill" }).click();
  await expect(card.getByText(/^Applied/)).toBeVisible();
  const { skills } = await (await page.request.get("/api/agent/skills")).json();
  expect(skills.map((s: { name: string }) => s.name)).toEqual(["Travel week"]);
  await close(page);
});

test("an empty conversation offers the interview as a chip", async ({ browser }) => {
  const page = await freshUser(browser);
  await koachOpener(page).click();
  const sheet = page.getByRole("dialog", { name: "Koach" });
  const chip = sheet.getByRole("button", { name: "Interview me for my Instructions" });
  await expect(chip).toBeVisible();
  await shot(page, "empty-chip");
  await chip.click();
  await expect(sheet.getByText("Instructions interview")).toBeVisible();
  await expect(
    sheet.getByRole("list", { name: "Conversation with Koach" }).getByText(/Stub reply/),
  ).toBeVisible();
  await close(page);
});
