import { type Locator, type Page, type Route, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";
import { koachOpener } from "./koach";
import { routeOnce } from "./routes";

// Tell Koach and the conversation (T26, ADR 0004) against the real backend
// with the stub model, which answers "Stub reply <hash>." and fails on
// "[force-model-failure]". Tool-call rows the stub cannot make are added to
// the real conversation in the browser, pointing at real entries.

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-conversation-${name}.png`),
    animations: "disabled",
  });
}

const STUB_REPLY = /^Stub reply [0-9a-f]{8}\.$/;

// Each project talks as its own synthetic User, since a User has one reply at a time.
async function signInFresh(page: Page) {
  await signInAs(page, `talk-${test.info().project.name}`);
  await landsOnToday(page);
  const headers = { Origin: new URL(page.url()).origin };
  expect(
    (
      await page.request.patch("/api/profile", {
        data: { time_zone: "America/New_York", units: "us" },
        headers,
      })
    ).ok(),
  ).toBe(true);
  expect(
    (
      await page.request.put("/api/agent-mode", {
        data: { agent_mode: "apply_directly" },
        headers,
      })
    ).ok(),
  ).toBe(true);
  return headers;
}

async function freshPage(browser: import("@playwright/test").Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: "America/New_York",
    locale: "en-US",
  });
}

async function openConversation(page: Page) {
  // The bar shows a kept draft in place of its placeholder, so find it by place.
  await koachOpener(page).click();
  const sheet = page.getByRole("dialog", { name: "Koach" });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByText("Loading the conversation…")).toBeHidden();
  return sheet;
}

/** Each run's words are its own, since Turns are kept forever (PRIV-9). */
const words = (text: string) => `${text} (${test.info().project.name} ${Date.now()})`;

/** Sends as a person would: Enter at a keyboard; on a phone return starts a new line, so Send. */
const send = async (sheet: Locator, box: Locator) =>
  test.info().project.name === "phone"
    ? sheet.getByRole("button", { name: "Send" }).click()
    : box.press("Enter");

test("a sentence is sent, answered and saved, with the composer clear of the home indicator", async ({
  browser,
}) => {
  const page = await freshPage(browser);
  await signInFresh(page);
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setSafeAreaInsetsOverride", {
    insets: { top: 47, bottom: 34, left: 0, right: 0 },
  });
  await shot(page, "dock");

  const sheet = await openConversation(page);
  const box = sheet.getByRole("textbox", { name: "Message Koach" });
  await expect(box).toBeFocused();
  // Two lines: Shift+Enter breaks the line at a keyboard, return does on a phone.
  const typed = `8200 steps today\n${words("felt good")}`;
  await box.fill("8200 steps today");
  await box.press(test.info().project.name === "phone" ? "Enter" : "Shift+Enter");
  await box.pressSequentially(typed.split("\n")[1]);
  await expect(box).toHaveValue(typed);
  await send(sheet, box);
  const reply = sheet.locator("li[data-turn=agent]").last();
  await expect(reply.locator(".md")).toHaveText(STUB_REPLY);
  await expect(box).toHaveValue("");

  // On a phone the composer clears the home indicator (PLAT-8).
  const foot = sheet.locator("form.conversation-foot");
  if (test.info().project.name === "phone") {
    const padding = await foot.evaluate((el) =>
      Number.parseFloat(getComputedStyle(el).paddingBottom),
    );
    expect(padding).toBeGreaterThanOrEqual(34);
  }
  await shot(page, "replied");

  // Saved: a reload shows the same reply from the server.
  await page.reload();
  const again = await openConversation(page);
  // The saved Turn keeps the line break.
  await expect(again.locator("li[data-turn=person] p").last()).toHaveText(typed, {
    useInnerText: true,
  });

  // A keyboard shrinks the visual viewport; the composer stays inside it, under the header.
  if (test.info().project.name === "phone") {
    await page.setViewportSize({ width: 390, height: 844 - 336 });
    await expect
      .poll(() => foot.evaluate((el) => el.getBoundingClientRect().bottom))
      .toBeLessThanOrEqual(508);
    await expect(again.locator("#conversation-title")).toBeInViewport();
    await shot(page, "keyboard");
  }
  await page.close();
});

test("a stream dropped mid-reply recovers by re-reading the saved Turn", async ({ browser }) => {
  const page = await freshPage(browser);
  await signInFresh(page);
  let posts = 0;
  let saved = "";
  await page.route("**/api/conversation/turns", async (route) => {
    posts += 1;
    // The server runs the whole reply; the phone gets only its first piece.
    const response = await route.fetch();
    const body = await response.text();
    const frames = body.split("\n\n");
    saved = JSON.parse(
      (frames.find((f) => f.startsWith("event: done")) ?? "").split("data: ")[1] ?? "{}",
    ).text;
    const cut = frames.findIndex((f) => f.startsWith("event: text"));
    expect(cut).toBeGreaterThan(0);
    await route.fulfill({
      status: 200,
      headers: { "Content-Type": "text/event-stream" },
      body: `${frames.slice(0, cut + 1).join("\n\n")}\n\n`,
    });
  });
  // Hold the first re-read, so the recovering state can be seen.
  let release: () => void = () => {};
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  let reads = 0;
  await page.route("**/api/conversations/*", async (route: Route) => {
    if (route.request().method() === "GET" && posts > 0 && reads++ === 0) await held;
    await route.fallback();
  });

  const sheet = await openConversation(page);
  const said = words("Slept 7 hours");
  await sheet.getByRole("textbox", { name: "Message Koach" }).fill(said);
  await sheet.getByRole("button", { name: "Send" }).click();
  await expect(sheet.getByText(/The connection dropped\. Koach is still answering/)).toBeVisible();
  await shot(page, "recovering");
  release();

  const reply = sheet.locator("li[data-turn=agent]").last();
  await expect(reply.locator(".md")).toHaveText(saved);
  expect(saved).toMatch(STUB_REPLY);
  await expect(sheet.getByText(/The connection dropped/)).toBeHidden();
  await expect(sheet.getByRole("alert")).toHaveCount(0);
  await expect(page.getByText("Load failed")).toHaveCount(0);
  // Recovered by reading, not by sending again.
  expect(posts).toBe(1);
  // Once in the log; the header's title, named from this first message, isn't counted.
  await expect(
    sheet.getByRole("list", { name: "Conversation with Koach" }).getByText(said),
  ).toHaveCount(1);
  await shot(page, "recovered");
  await page.close();
});

test("a failed send keeps the text, with Send again", async ({ browser }) => {
  const page = await freshPage(browser);
  await signInFresh(page);
  // The first send never reaches the server.
  await routeOnce(page, "**/api/conversation/turns", (route) =>
    route.abort("internetdisconnected"),
  );
  const sheet = await openConversation(page);
  const box = sheet.getByRole("textbox", { name: "Message Koach" });
  const said = words("Two eggs and toast");
  await box.fill(said);
  await send(sheet, box);
  await expect(sheet.getByRole("alert")).toContainText(
    "That didn't reach Koach. What you typed is still here.",
  );
  await expect(box).toHaveValue(said);
  await shot(page, "not-sent");

  // Closing the sheet keeps the draft too (NFR-3).
  await sheet.getByRole("button", { name: "Close" }).click();
  // On a phone the Koach tab says so; on the web the field shows the draft too.
  if (test.info().project.name === "phone")
    await expect(koachOpener(page)).toHaveAccessibleDescription("Not sent");
  else
    await expect(page.getByRole("button", { name: /^Two eggs and toast/ })).toContainText(
      "Not sent",
    );
  await openConversation(page);
  await sheet.getByRole("button", { name: "Send again" }).click();
  await expect(sheet.locator("li[data-turn=agent]").last().locator(".md")).toHaveText(STUB_REPLY);
  await expect(sheet.getByRole("alert")).toHaveCount(0);
  // Its words show while it streams; nothing sends until it is done.
  await expect(sheet.locator("li[aria-busy=true]")).toHaveCount(0);

  // A reply that fails on the server says so, and keeps the words to send again.
  const failing = words("[force-model-failure] lunch");
  await box.fill(failing);
  await send(sheet, box);
  await expect(sheet.getByRole("alert")).toContainText("Koach couldn't finish that reply.");
  await expect(box).toHaveValue(failing);
  await expect(sheet.getByText("This reply didn't finish.").last()).toBeVisible();
  await shot(page, "reply-failed");
  await page.close();
});

test("Read only shows beside the title", async ({ browser }) => {
  const page = await freshPage(browser);
  const headers = await signInFresh(page);
  await page.request.put("/api/agent-mode", { data: { agent_mode: "read_only" }, headers });
  const sheet = await openConversation(page);
  await expect(sheet.getByText("Agent mode: Read only")).toBeVisible();
  const said = words("Record 9000 steps");
  await sheet.getByRole("textbox", { name: "Message Koach" }).fill(said);
  await sheet.getByRole("button", { name: "Send" }).click();
  await expect(sheet.locator("li[data-turn=agent]").last().locator(".md")).toHaveText(STUB_REPLY);
  await shot(page, "read-only");
  await page.request.put("/api/agent-mode", { data: { agent_mode: "apply_directly" }, headers });
  await page.close();
});

test("Koach fills a phone's screen; on the web it is a resizable panel that can fill the window", async ({
  browser,
}) => {
  const page = await freshPage(browser);
  await signInFresh(page);
  const sheet = page.getByRole("dialog", { name: "Koach" });
  const field = page.locator(".tell-koach-dock");
  const box = sheet.getByRole("textbox", { name: "Message Koach" });
  const fullScreen = sheet.getByRole("button", { name: "Full screen" });

  if (test.info().project.name === "phone") {
    // No Tell Koach footer: the centre tab opens Koach over the whole screen, tabs included.
    await expect(field).toBeHidden();
    await koachOpener(page).click();
    await expect(sheet.locator("#conversation-title")).toBeVisible();
    // After its rise, to the pixel.
    await expect
      .poll(async () => Object.values((await sheet.boundingBox()) ?? {}).map(Math.round))
      .toEqual([0, 0, 390, 844]);
    expect(
      await page.evaluate(() => !!document.elementFromPoint(195, 820)?.closest("dialog")),
    ).toBe(true);
    await expect(fullScreen).toBeHidden();
    // Two lines tall and the sheet's full width, with its tools beneath.
    const typed = await box.boundingBox();
    expect(typed?.height ?? 0).toBeGreaterThanOrEqual(56);
    expect(typed?.width ?? 0).toBeGreaterThan(330);
    await shot(page, "full-phone");
    await page.close();
    return;
  }

  await koachOpener(page).click();
  await expect(sheet.locator("#conversation-title")).toBeVisible();
  // One composer: the field gives way while the panel is open, and the screen makes room.
  await expect(field).toBeHidden();
  await expect.poll(() => sheet.boundingBox()).toEqual({ x: 1000, y: 0, width: 440, height: 900 });
  const screen = await page.locator("main").boundingBox();
  expect((screen?.x ?? 0) + (screen?.width ?? 0)).toBeLessThanOrEqual(1000);

  // Dragged from its left edge, the panel widens.
  const handle = await sheet.getByRole("separator", { name: "Resize Koach" }).boundingBox();
  const y = (handle?.y ?? 0) + 200;
  await page.mouse.move((handle?.x ?? 0) + 3, y);
  await page.mouse.down();
  await page.mouse.move((handle?.x ?? 0) - 97, y, { steps: 5 });
  await page.mouse.up();
  await expect.poll(async () => (await sheet.boundingBox())?.width).toBe(540);
  await shot(page, "panel");

  // Full screen: the whole window, Chats beside, the conversation at a reading width.
  await fullScreen.click();
  await expect.poll(() => sheet.boundingBox()).toEqual({ x: 0, y: 0, width: 1440, height: 900 });
  await expect(sheet.locator("#conversations-title")).toBeVisible();
  const composer = await sheet.locator(".conversation-compose").boundingBox();
  expect(composer?.width).toBe(760);
  expect((composer?.x ?? 0) + (composer?.width ?? 0) / 2).toBe(256 + (1440 - 256) / 2);
  await shot(page, "full");

  // Remembered: Koach opens full again, and leaving it returns to the panel at its width.
  await sheet.getByRole("button", { name: "Close" }).click();
  await expect(field).toBeVisible();
  await koachOpener(page).click();
  await expect(fullScreen).toHaveAttribute("aria-pressed", "true");
  await fullScreen.click();
  await expect.poll(async () => (await sheet.boundingBox())?.width).toBe(540);
  await page.close();
});

test("tool calls read as a Looked at line and rows with Edit and Delete; an external agent's Turn is named", async ({
  browser,
}) => {
  const page = await freshPage(browser);
  const headers = await signInFresh(page);
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(
    new Date(),
  );
  const steps = crypto.randomUUID();
  const weight = crypto.randomUUID();
  const sleep = crypto.randomUUID();
  for (const [id, kind, value] of [
    [steps, "steps", { value: "8200", unit: "count" }],
    [weight, "body_weight", { value: "185.4", unit: "lb" }],
    [sleep, "sleep", { value: "7.5", unit: "h" }],
  ] as const) {
    const made = await page.request.post("/api/measurements", {
      data: { id, kind, local_date: today, value },
      headers,
    });
    expect(made.ok()).toBe(true);
  }
  // Skill names are unique per User, so each run names its own.
  const skill = crypto.randomUUID();
  const skillName = `Deload week ${Date.now()}`;
  expect(
    (
      await page.request.post("/api/agent/skills", {
        data: {
          id: skill,
          name: skillName,
          when_to_use: "When I say it is a deload week",
          instructions: "Halve every working set.",
        },
        headers,
      })
    ).ok(),
  ).toBe(true);
  const at = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString();
  const person = crypto.randomUUID();
  const call = (
    position: number,
    tool: string,
    entry_id: string | null = null,
    skill_id: string | null = null,
  ) => ({ position, tool, status: "done", entry_id, skill_id });
  const turns = [
    {
      id: person,
      author: "person",
      agent_id: null,
      agent_name: null,
      reply_to: null,
      text: "8200 steps today, and make my strength habit 4 a week from Wednesday",
      photo_count: 0,
      status: "done",
      started_at: at(3),
      tool_calls: [],
    },
    {
      id: crypto.randomUUID(),
      author: "agent",
      agent_id: "koach",
      agent_name: "Koach",
      reply_to: person,
      text: "Recorded 8,200 steps and set your strength habit to 4 a week from Wednesday.",
      photo_count: 0,
      status: "done",
      started_at: at(3),
      tool_calls: [
        call(0, "read_profile"),
        call(1, "read_current_season"),
        call(2, "load_skill", null, skill),
        call(3, "record_entry", steps),
        call(4, "set_habit_target"),
        call(5, "edit_measurement", sleep),
      ],
    },
    {
      id: crypto.randomUUID(),
      author: "agent",
      agent_id: crypto.randomUUID(),
      agent_name: "Claude Code",
      reply_to: null,
      text: null,
      photo_count: 0,
      status: "done",
      started_at: at(1),
      tool_calls: [
        call(0, "list_entries"),
        call(1, "record_entry", weight),
        call(2, "delete_entry"),
      ],
    },
  ];
  // A conversation the 2-hour rule resumes, holding these Turns (T81).
  const chat = crypto.randomUUID();
  await page.route("**/api/conversations", async (route) => {
    const response = await route.fetch();
    const real = await response.json();
    await route.fulfill({ response, json: { ...real, resume: chat } });
  });
  await page.route(`**/api/conversations/${chat}`, (route) =>
    route.fulfill({
      json: {
        id: chat,
        title: "8200 steps today",
        started_by: "person",
        archived: false,
        turns,
        agent_mode: "apply_directly",
      },
    }),
  );

  const sheet = await openConversation(page);
  const koach = sheet.locator("li[data-turn=agent]").nth(-2);
  await expect(koach.getByText("Looked at your profile and the current season")).toBeVisible();
  await expect(koach.getByText(`Looked at skill ${skillName}`)).toBeVisible();
  await expect(koach.getByText("Recorded Steps")).toBeVisible();
  await expect(koach.getByText("8,200 steps", { exact: true })).toBeVisible();
  await expect(koach.getByText("Changed a habit target")).toBeVisible();
  // An agent's edit reads as a change, not a new record (ADR 0008).
  await expect(koach.getByText("Changed Sleep")).toBeVisible();
  await expect(koach.getByRole("link", { name: "See it in Season" })).toBeVisible();
  const claude = sheet.locator("li[data-turn=agent]").last();
  await expect(claude.getByText(/^Claude Code · external agent ·/)).toBeVisible();
  await expect(claude.getByText("Looked at your log")).toBeVisible();
  await expect(claude.getByText("185.4 lb", { exact: true })).toBeVisible();
  await expect(claude.getByText("Deleted an entry")).toBeVisible();
  await shot(page, "tool-calls");

  // Edit opens the entry's own sheet.
  await koach.getByRole("button", { name: "Edit Steps" }).click();
  const edit = page.getByRole("dialog", { name: "Steps" });
  await expect(edit).toBeVisible();
  await edit.getByRole("button", { name: "Close" }).click();
  await expect(edit).toBeHidden();

  // Delete asks once more, then the row reads as deleted.
  await claude.getByRole("button", { name: "Delete Body weight" }).click();
  await claude.getByRole("button", { name: "Yes, delete Body weight" }).click();
  await expect(claude.getByText("Recorded an entry · Deleted since")).toBeVisible();
  expect((await page.request.get(`/api/entries/${weight}`)).status()).toBe(404);
  await shot(page, "deleted");
  await page.request.delete(`/api/entries/${steps}`, { headers });
  await page.request.delete(`/api/entries/${sleep}`, { headers });
  await page.request.delete(`/api/agent/skills/${skill}`, { headers });
  await page.close();
});
