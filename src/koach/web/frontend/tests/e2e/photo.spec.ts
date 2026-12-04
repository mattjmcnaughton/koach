import { type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";
import { koachOpener } from "./koach";

// Meal photos and clarifying questions (T20, TDD 8) against the real backend
// with the stub model. The photo is synthetic: a plate drawn on a canvas. The
// stub cannot ask, so the question flow answers the Turn route in the browser
// and checks what the sheet sends.

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-photo-${name}.png`),
    animations: "disabled",
  });
}

/** A synthetic meal: a plate with chicken, rice and greens, as a JPEG. */
async function mealPhoto(page: Page): Promise<Buffer> {
  const base64 = await page.evaluate(async () => {
    const canvas = document.createElement("canvas");
    canvas.width = 1200;
    canvas.height = 900;
    const c = canvas.getContext("2d");
    if (!c) throw new Error("no canvas");
    c.fillStyle = "#c9b8a0";
    c.fillRect(0, 0, 1200, 900);
    const blob = (x: number, y: number, r: number, color: string) => {
      c.fillStyle = color;
      c.beginPath();
      c.arc(x, y, r, 0, Math.PI * 2);
      c.fill();
    };
    blob(600, 450, 380, "#f6f3ec");
    blob(470, 380, 130, "#f2efe6");
    blob(480, 400, 110, "#fbfaf5");
    blob(720, 360, 120, "#b9772f");
    blob(650, 590, 90, "#3f7a3a");
    blob(760, 580, 70, "#4c8c45");
    const out = await new Promise<Blob | null>((r) => canvas.toBlob(r, "image/jpeg", 0.9));
    if (!out) throw new Error("no blob");
    const url = await new Promise<string>((r) => {
      const reader = new FileReader();
      reader.onload = () => r(String(reader.result));
      reader.readAsDataURL(out);
    });
    return url.slice(url.indexOf(",") + 1);
  });
  return Buffer.from(base64, "base64");
}

async function signInFresh(page: Page) {
  await signInAs(page, `photo-${test.info().project.name}`);
  await landsOnToday(page);
  const headers = { Origin: new URL(page.url()).origin };
  for (const [path, data] of [
    ["/api/profile", { time_zone: "America/New_York", units: "us" }],
    ["/api/agent-mode", { agent_mode: "apply_directly" }],
  ] as const) {
    const method = path === "/api/profile" ? page.request.patch : page.request.put;
    expect((await method.call(page.request, path, { data, headers })).ok()).toBe(true);
  }
}

async function freshPage(browser: import("@playwright/test").Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: "America/New_York",
    locale: "en-US",
  });
}

const sheetOf = (page: Page) => page.getByRole("dialog", { name: "Koach" });

test("the composer's camera attaches a photo, and the Turn records only that one was sent", async ({
  browser,
}) => {
  const page = await freshPage(browser);
  await signInFresh(page);
  const photo = await mealPhoto(page);
  await koachOpener(page).click();
  // A file input for images with no `capture`: iOS offers the camera and the library.
  const input = sheetOf(page).locator("input[type=file]");
  await expect(input).toHaveAttribute("accept", "image/*");
  expect(await input.getAttribute("capture")).toBeNull();
  await shot(page, "composer");

  const posted: { text: string; photos?: string[] }[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/api/conversation/turns")) posted.push(request.postDataJSON());
  });
  await input.setInputFiles({ name: "meal.jpg", mimeType: "image/jpeg", buffer: photo });
  const sheet = sheetOf(page);
  await expect(sheet).toBeVisible();
  await expect(sheet.getByRole("img", { name: "Attached 1 of 1" })).toBeVisible();
  await expect(
    sheet.getByText("Koach reads photos for this reply and never keeps them."),
  ).toBeVisible();
  await shot(page, "attached");

  const said = `lunch (${test.info().project.name} ${Date.now()})`;
  await sheet.getByRole("textbox", { name: "Message Koach" }).fill(said);
  await sheet.getByRole("button", { name: "Send" }).click();
  await expect(sheet.locator("li[data-turn=agent]").last().locator(".md")).toHaveText(
    /^Stub reply [0-9a-f]{8}\.$/,
  );
  // Sent as a shrunk JPEG in the same body; then the composer lets it go.
  expect(posted).toHaveLength(1);
  const sent = Buffer.from(posted[0].photos?.[0] ?? "", "base64");
  expect(sent.subarray(0, 2).toString("hex")).toBe("ffd8");
  await expect(sheet.getByRole("img", { name: "Attached 1 of 1" })).toBeHidden();

  // Saved: the person's Turn shows a Photo chip from `photo_count` after a reload,
  // in the same chat, resumed as its last message is under 2 hours old (T81).
  await page.reload();
  await koachOpener(page).click();
  const again = sheetOf(page);
  const mine = again.locator("li[data-turn=person]").filter({ hasText: said });
  await expect(mine.getByText("Photo", { exact: true })).toBeVisible();
  await shot(page, "sent");

  // Closing the sheet drops an attached photo.
  await again
    .locator("input[type=file]")
    .setInputFiles({ name: "meal.jpg", mimeType: "image/jpeg", buffer: photo });
  await expect(again.getByRole("img", { name: "Attached 1 of 1" })).toBeVisible();
  await again.getByRole("button", { name: "Close" }).click();
  await koachOpener(page).click();
  await expect(sheetOf(page).getByRole("img", { name: "Attached 1 of 1" })).toBeHidden();
  await page.close();
});

test("a clarifying question is answered by a tap, sent with the same photo", async ({
  browser,
}) => {
  const page = await freshPage(browser);
  await signInFresh(page);
  const photo = await mealPhoto(page);
  const bodies: { id: string; text: string; photos?: string[] }[] = [];
  const frame = (event: object) =>
    `event: ${(event as { type: string }).type}\ndata: ${JSON.stringify(event)}\n\n`;
  const question = {
    type: "tool_call",
    position: 0,
    tool: "ask_clarifying_question",
    status: "done",
    entry_id: null,
    question: "About a cup of rice, or more?",
    options: ["About a cup", "Two cups", "Half a cup"],
  };
  // The stub cannot ask, so the route answers here: first a question, then a reply.
  const saved: object[] = [];
  const at = new Date().toISOString();
  const turnOf = (id: string, author: "person" | "agent", text: string | null, extra = {}) => ({
    id,
    author,
    agent_id: author === "agent" ? "koach" : null,
    agent_name: author === "agent" ? "Koach" : null,
    reply_to: null,
    text,
    photo_count: 0,
    status: "done",
    started_at: at,
    tool_calls: [],
    ...extra,
  });
  await page.route("**/api/conversation/turns", async (route) => {
    const body = route.request().postDataJSON();
    bodies.push(body);
    const agent = crypto.randomUUID();
    const { type: _, ...call } = question;
    saved.push(
      turnOf(body.id, "person", body.text || null, { photo_count: body.photos?.length ?? 0 }),
      bodies.length === 1
        ? turnOf(agent, "agent", "", { reply_to: body.id, tool_calls: [call] })
        : turnOf(agent, "agent", "Recorded chicken with a cup of rice. The photo isn't kept.", {
            reply_to: body.id,
          }),
    );
    const started = frame({ type: "started", person_turn_id: body.id, agent_turn_id: agent });
    const rest =
      bodies.length === 1
        ? frame(question) + frame({ type: "done", turn_id: agent, text: "" })
        : frame({ type: "text", delta: "Recorded chicken with a cup of rice. " }) +
          frame({ type: "text", delta: "The photo isn't kept." }) +
          frame({
            type: "done",
            turn_id: agent,
            text: "Recorded chicken with a cup of rice. The photo isn't kept.",
          });
    await route.fulfill({
      status: 200,
      headers: { "Content-Type": "text/event-stream" },
      body: started + rest,
    });
  });
  // The conversation as the server would save it.
  await page.route("**/api/conversations/*", (route) =>
    route.fulfill({
      json: {
        id: crypto.randomUUID(),
        title: "lunch",
        started_by: "person",
        archived: false,
        turns: saved,
        agent_mode: "apply_directly",
      },
    }),
  );

  await koachOpener(page).click();
  await sheetOf(page)
    .locator("input[type=file]")
    .setInputFiles({ name: "meal.jpg", mimeType: "image/jpeg", buffer: photo });
  const sheet = sheetOf(page);
  await sheet.getByRole("textbox", { name: "Message Koach" }).fill("lunch");
  await sheet.getByRole("button", { name: "Send" }).click();

  const asked = sheet.getByRole("group", { name: "Question from Koach" });
  await expect(asked.getByText("About a cup of rice, or more?")).toBeVisible();
  await expect(sheet.getByText("Sent again with your answer")).toBeVisible();
  // Each answer is a 44-point target (NFR-4).
  for (const option of question.options) {
    const box = await asked.getByRole("button", { name: option }).boundingBox();
    expect(box?.height).toBeGreaterThanOrEqual(44);
  }
  await shot(page, "question");

  await asked.getByRole("button", { name: "About a cup" }).click();
  await expect(sheet.getByText("The photo isn't kept.", { exact: false })).toBeVisible();
  await expect(sheet.getByText("You answered: About a cup")).toBeVisible();
  expect(bodies).toHaveLength(2);
  expect(bodies[0].photos).toHaveLength(1);
  expect(bodies[1].text).toBe("About a cup");
  expect(bodies[1].photos).toEqual(bodies[0].photos);
  expect(bodies[1].id).not.toBe(bodies[0].id);
  await expect(sheet.getByRole("img", { name: "Attached 1 of 1" })).toBeHidden();
  await shot(page, "answered");
  await page.close();
});
