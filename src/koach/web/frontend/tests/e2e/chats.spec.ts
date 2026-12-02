import { type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";

// Several conversations (T81, ADR 0017) against the real backend with the stub
// model: the list one tap from the bar, a new chat titled by its first
// message, the 2-hour rule resuming it, Open offers, and no mic on iPhone.

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-chats-${name}.png`),
    animations: "disabled",
  });
}

const IPHONE =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 19_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.1 Mobile/15E148 Safari/604.1";

async function freshUser(browser: import("@playwright/test").Browser) {
  const phone = test.info().project.name === "phone";
  const user = `chats-${test.info().project.name}`;
  const newPage = () =>
    browser.newPage({
      storageState: { cookies: [], origins: [] },
      timezoneId: "America/New_York",
      locale: "en-US",
      ...(phone ? { userAgent: IPHONE } : {}),
    });
  const first = await newPage();
  await signInAs(first, user);
  await landsOnToday(first);
  const origin = { Origin: new URL(first.url()).origin };
  expect((await first.request.post("/api/delete-all-my-data", { headers: origin })).ok()).toBe(
    true,
  );
  await first.close();
  const page = await newPage();
  await signInAs(page, user);
  await landsOnToday(page);
  const headers = { Origin: new URL(page.url()).origin };
  await page.request.patch("/api/profile", {
    data: { time_zone: "America/New_York", units: "us" },
    headers,
  });
  await page.request.put("/api/agent-mode", { data: { agent_mode: "ask_first" }, headers });
  return { page, headers };
}

async function send(page: Page, headers: object, text: string, conversation_id?: string) {
  const response = await page.request.post("/api/conversation/turns", {
    data: { id: crypto.randomUUID(), text, ...(conversation_id ? { conversation_id } : {}) },
    headers: { ...headers, Accept: "text/event-stream" },
  });
  expect(response.ok(), await response.text()).toBe(true);
}

test("chats: a new chat, the list, resuming it, and Open offers", async ({ browser }) => {
  const { page, headers } = await freshUser(browser);
  const dock = page.locator(".tell-koach-dock");

  // A first message makes the chat, titled by its words.
  await dock.locator("button[aria-haspopup=dialog]").click();
  const sheet = page.getByRole("dialog", { name: "Koach" });
  await expect(sheet.locator("#conversation-title")).toHaveText("New chat");
  // No mic on iPhone: the keyboard's dictation key is the voice there.
  if (test.info().project.name === "phone")
    await expect(sheet.getByRole("button", { name: "Dictate" })).toHaveCount(0);
  await sheet.getByRole("textbox", { name: "Message Koach" }).fill("Slept six hours");
  await sheet.getByRole("button", { name: "Send" }).click();
  await expect(sheet.locator("li[data-turn=agent]").last()).toContainText(/Stub reply/);
  await sheet.getByRole("button", { name: "Close" }).click();

  // Under 2 hours: Tell Koach resumes it, and says so.
  await dock.locator("button[aria-haspopup=dialog]").click();
  await expect(sheet.locator("#conversation-title")).toHaveText("Slept six hours");
  await expect(sheet.getByText(/^Resumed · last message/)).toBeVisible();
  await shot(page, "resumed");
  await sheet.getByRole("button", { name: "Close" }).click();

  // Two offers in two other chats: Today counts them and opens the filter.
  const rest = (days: number) =>
    `[stub-calls] ${JSON.stringify([
      {
        tool: "plan_rest",
        args: { local_date: new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10) },
      },
    ])}`;
  await send(page, headers, `Rest tomorrow? ${rest(1)}`, crypto.randomUUID());
  await send(page, headers, `Rest Friday? ${rest(3)}`, crypto.randomUUID());
  await page.reload();
  const line = page.getByRole("button", { name: "2 open offers" });
  await expect(line).toBeVisible();
  await line.click();
  const offers = page.getByRole("dialog", { name: "Koach" });
  await expect(offers.getByRole("button", { name: /^Open offers · 2/ })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(
    offers.getByRole("list", { name: "Conversations" }).getByText("Offer", { exact: true }),
  ).toHaveCount(2);
  await shot(page, "open-offers");

  // A row opens its chat at its offer.
  await offers
    .getByRole("list", { name: "Conversations" })
    .getByRole("button", { name: /^Rest Friday/ })
    .click();
  await expect(offers.getByRole("listitem", { name: "Koach's offer" })).toBeVisible();
  await shot(page, "at-offer");
  await page.close();
});
