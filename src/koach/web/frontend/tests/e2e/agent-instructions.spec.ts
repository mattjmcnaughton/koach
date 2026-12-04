import { type Locator, type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";

// What the person sees, scrolled to the part being proved.
async function shot(page: Page, name: string, at?: Locator) {
  await page.evaluate(() => document.fonts.ready);
  if (at) await at.evaluate((element) => element.scrollIntoView({ block: "center" }));
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
  });
}

// Each project has its own synthetic User, so the agent mode, Instructions and
// skills one run changes never race the other project or another spec.
async function signInAgentUser(page: Page) {
  await signInAs(page, `agent-${test.info().project.name}`);
  await landsOnToday(page);
}

const origin = (page: Page) => ({ Origin: new URL(page.url()).origin });

// Start from known values: a run stopped part way leaves its changes behind.
async function reset(page: Page) {
  const headers = origin(page);
  expect(
    (
      await page.request.put("/api/agent-mode", { headers, data: { agent_mode: "apply_directly" } })
    ).ok(),
  ).toBe(true);
  const saved = await (await page.request.get("/api/agent/instructions")).json();
  if (saved.text !== "") {
    const cleared = await page.request.put("/api/agent/instructions", {
      headers,
      data: { text: "", expected_revision: saved.revision },
    });
    expect(cleared.ok()).toBe(true);
  }
  const { time_zone } = await (await page.request.get("/api/profile")).json();
  const to = new Intl.DateTimeFormat("en-CA", { timeZone: time_zone }).format(new Date());
  const from = new Date(Date.parse(`${to}T00:00:00Z`) - 365 * 86_400_000)
    .toISOString()
    .slice(0, 10);
  const { entries } = await (
    await page.request.get("/api/entries", { params: { from, to } })
  ).json();
  for (const entry of entries) {
    const gone = await page.request.delete(`/api/entries/${entry.id}`, { headers });
    expect(gone.ok()).toBe(true);
  }
  const { skills } = await (await page.request.get("/api/agent/skills")).json();
  for (const skill of skills) {
    const gone = await page.request.delete(`/api/agent/skills/${skill.id}`, { headers });
    expect(gone.ok()).toBe(true);
  }
}

test.describe.configure({ mode: "serial" });
// Not the shared Sign-in: each test signs in its own agent User.
test.use({
  storageState: { cookies: [], origins: [] },
  contextOptions: { reducedMotion: "reduce" },
});

test.beforeEach(async ({ page }) => {
  await signInAgentUser(page);
  await reset(page);
});

test("You groups the agent's settings, and the agent mode saves", async ({ page }) => {
  await page.goto("/you");
  const agent = page.getByRole("region", { name: "Agent" });
  await expect(agent.getByRole("radio", { name: /Apply directly/ })).toBeChecked();
  await expect(agent).toContainText("Koach can do what you can, except these settings");
  await expect(agent.getByRole("link", { name: /Instructions/ })).toContainText("Not written yet");
  await expect(agent.getByRole("link", { name: /Skills/ })).toContainText("None yet");
  await expect(agent.getByRole("link", { name: /Model key/ })).toBeVisible();
  await expect(agent.getByRole("link", { name: /External agents/ })).toBeVisible();
  // What the person keeps is a ruled list; each row opens its own screen.
  const keeps = page.getByRole("region", { name: "What you keep" });
  await expect(keeps.getByRole("link", { name: /Body weight/ })).toBeVisible();
  await expect(keeps.getByRole("link", { name: /Usual meals/ })).toBeVisible();
  await expect(keeps.getByRole("link", { name: /Progression rules/ })).toBeVisible();
  await shot(page, "you");
  await shot(page, "you-agent", agent);
  await keeps.getByRole("link", { name: /Where your data goes/ }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Where your data goes");
  await expect(page.getByRole("region", { name: "Where your data goes" })).toContainText("Neon");
  await shot(page, "you-processors", page.getByRole("region", { name: "Where your data goes" }));
  await page.goBack();

  await agent.getByRole("radio", { name: /Read only/ }).check();
  await expect
    .poll(async () => (await (await page.request.get("/api/agent-mode")).json()).agent_mode)
    .toBe("read_only");
  await page.reload();
  await expect(page.getByRole("radio", { name: /Read only/ })).toBeChecked();
  await shot(page, "you-agent-mode-read-only", page.getByRole("region", { name: "Agent" }));

  // A failed change keeps the choice on screen and says which mode still applies.
  await page.route("**/api/agent-mode", (route) =>
    route.request().method() === "PUT" ? route.abort() : route.fallback(),
  );
  await page.getByRole("radio", { name: /Apply directly/ }).check();
  await expect(page.getByRole("alert")).toHaveText(/The agent mode is still Read only/);
  await expect(page.getByRole("radio", { name: /Apply directly/ })).toBeChecked();
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
});

test("Weigh in from You records a body weight, newest first", async ({ page }) => {
  await page.goto("/you");
  await page.getByRole("link", { name: /Body weight/ }).click();
  const weight = page.getByRole("region", { name: "Body weight" });
  await weight.getByRole("button", { name: "Weigh in" }).click();
  const sheet = page.getByRole("dialog", { name: "Weigh in" });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByRole("radio")).toHaveCount(0);
  await sheet.getByLabel(/Weight in/).fill("81.5");
  await shot(page, "you-weigh-in");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toHaveCount(0);
  await expect(weight.getByRole("button").filter({ hasText: "Today" }).first()).toContainText(
    "81.5",
  );
  await shot(page, "you-body-weight", weight);
  // You's row shows the newest weight and its day.
  await page.goBack();
  await expect(page.getByRole("link", { name: /Body weight/ })).toContainText("81.5 lb · Today");
});

test("Instructions: empty, a preview through SafeText, and a stale save kept", async ({ page }) => {
  await page.goto("/you");
  await page.getByRole("link", { name: /Instructions/ }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Instructions");
  const field = page.getByLabel("Your instructions");
  await expect(field).toHaveValue("");
  await expect(page.getByText("Nothing yet.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Save" })).toBeDisabled();
  await shot(page, "instructions-empty");

  const text =
    "## Training\nI lift early, so a workout before 7 am counts for that day.\n<b>not bold</b> and [a guide](https://example.test/guide) and [bad](javascript:alert(1))";
  await field.fill(text);
  const preview = page.getByRole("region", { name: "Preview" });
  await expect(preview).toContainText("<b>not bold</b>");
  await expect(preview.locator("b")).toHaveCount(0);
  await expect(preview.getByRole("link", { name: "a guide" })).toHaveAttribute(
    "href",
    "https://example.test/guide",
  );
  await expect(preview.getByRole("link", { name: "bad" })).toHaveCount(0);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await shot(page, "instructions-preview", preview);

  // Another tab saves first: this one keeps what was typed and offers Save again.
  const stored = await (await page.request.get("/api/agent/instructions")).json();
  const other = await page.request.put("/api/agent/instructions", {
    headers: origin(page),
    data: { text: "Written in another tab.", expected_revision: stored.revision },
  });
  expect(other.ok()).toBe(true);
  await field.fill(`${text}\nCall my Saturday ride the long one.`);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("alert")).toHaveText(/changed in another tab/);
  await expect(field).toHaveValue(`${text}\nCall my Saturday ride the long one.`);
  await expect(page.getByRole("button", { name: "Save again" })).toBeEnabled();
  await shot(page, "instructions-conflict", page.getByRole("alert"));

  await page.getByRole("button", { name: "Save again" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await expect
    .poll(async () => (await (await page.request.get("/api/agent/instructions")).json()).text)
    .toContain("the long one");

  await page.getByRole("link", { name: "You" }).first().click();
  await expect(page.getByRole("link", { name: /Instructions/ })).toContainText("Training");
});

test("Skills: a new skill, one turned off, and a name clash", async ({ page }) => {
  await page.goto("/you/skills");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Skills");
  await expect(page.getByText("None yet.")).toBeVisible();

  await page.getByRole("button", { name: "New skill" }).click();
  let sheet = page.getByRole("dialog", { name: "New skill" });
  await sheet.getByLabel("Name").fill("Deload week");
  await sheet.getByLabel("When to use").fill("When I say it's a deload week");
  await sheet.getByLabel("Instructions").fill("Plan each lift at about 60% of its usual load.");
  await shot(page, "skills-new");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toHaveCount(0);

  await page.getByRole("button", { name: "New skill" }).click();
  sheet = page.getByRole("dialog", { name: "New skill" });
  await sheet.getByLabel("Name").fill("Logging a long ride");
  await sheet.getByLabel("When to use").fill("When I tell you about a ride over two hours");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toHaveCount(0);

  const list = page.getByRole("region", { name: "Your skills" });
  const deload = list.getByRole("switch", { name: "Use Deload week" });
  await expect(deload).toBeChecked();
  // Opened once before the switch is used, so a cached copy would still say On.
  await list.getByRole("button", { name: /Deload week/ }).click();
  await expect(page.getByRole("dialog", { name: "Deload week" }).getByLabel(/^On/)).toBeChecked();
  await page
    .getByRole("dialog", { name: "Deload week" })
    .getByRole("button", { name: "Close" })
    .click();
  await deload.click();
  await expect(deload).not.toBeChecked();
  await expect(deload).toBeEnabled();
  await expect(list.getByText("Off", { exact: true })).toBeVisible();
  await expect
    .poll(async () => {
      const { skills } = await (await page.request.get("/api/agent/skills")).json();
      return skills.find((s: { name: string }) => s.name === "Deload week")?.enabled;
    })
    .toBe(false);
  await expect(list.getByRole("switch", { name: "Use Logging a long ride" })).toBeChecked();
  await shot(page, "skills-list-one-off");
  await list.getByRole("button", { name: /Deload week/ }).click();
  const reopened = page.getByRole("dialog", { name: "Deload week" });
  await expect(reopened.getByLabel(/^On/)).not.toBeChecked();
  await reopened.getByRole("button", { name: "Close" }).click();

  // The same name in other letters clashes, and the typed text stays.
  await page.getByRole("button", { name: "New skill" }).click();
  sheet = page.getByRole("dialog", { name: "New skill" });
  await sheet.getByLabel("Name").fill("deload WEEK");
  await sheet.getByLabel("When to use").fill("Another deload");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet.getByRole("alert")).toHaveText(
    /already have a skill named “deload WEEK”, whatever its capitals/,
  );
  await expect(sheet.getByLabel("When to use")).toHaveValue("Another deload");
  await expect(sheet.getByRole("button", { name: "Save again" })).toBeVisible();
  await shot(page, "skills-name-clash");
  await sheet.getByRole("button", { name: "Close" }).click();

  await page.goto("/you");
  await expect(page.getByRole("link", { name: /Skills/ })).toContainText("2 skills, 1 off");
});
