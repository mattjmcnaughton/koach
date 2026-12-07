import { type Browser, type Page, expect, test } from "@playwright/test";
import { landsOnToday, signInAs } from "./keycloak";

// You › Reminders (T79) in each state. The browser's push manager and
// permission are stubbed, and the server's key is supplied by a route, so no
// real push service is reached. All data is synthetic.

const IPHONE_UA =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1";
// A valid P-256 point (RFC 8291 Appendix A), standing in for the server's key.
const KEY =
  "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4";

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
  });
}

/** A page as the Home Screen app (standalone), with push stubbed. */
async function open(
  browser: Browser,
  options: { iphone: boolean; standalone: boolean; permission: NotificationPermission },
) {
  const phone = test.info().project.name === "phone";
  const page = await browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: "America/New_York",
    ...(options.iphone && phone ? { userAgent: IPHONE_UA } : {}),
  });
  await page.addInitScript(
    ({ standalone, permission, auth, p256dh }) => {
      const w = window as unknown as Record<string, unknown>;
      w.__permission = permission;
      Object.defineProperty(Notification, "permission", { get: () => w.__permission });
      Notification.requestPermission = async () => {
        if (w.__permission === "default") w.__permission = "granted";
        return w.__permission as NotificationPermission;
      };
      Object.defineProperty(navigator, "standalone", { get: () => standalone });
      let sub: unknown = null;
      const make = () => {
        const endpoint = `https://web.push.apple.com/stub-${crypto.randomUUID()}`;
        return {
          endpoint,
          toJSON: () => ({ endpoint, keys: { p256dh, auth } }),
          unsubscribe: async () => {
            sub = null;
            return true;
          },
        };
      };
      PushManager.prototype.getSubscription = async () => sub as PushSubscription | null;
      PushManager.prototype.subscribe = async () => {
        sub ??= make();
        return sub as PushSubscription;
      };
    },
    {
      standalone: options.standalone,
      permission: options.permission,
      auth: "BTBZMqHH6r4Tts7J_aSIgg",
      p256dh: KEY,
    },
  );
  // The server's application key, as with VAPID_PRIVATE_KEY set.
  await page.route("**/api/reminders", async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    const json = await response.json();
    await route.fulfill({ response, json: { ...json, vapid_public_key: KEY } });
  });
  await signInAs(page, `reminders-${test.info().project.name}`);
  await landsOnToday(page);
  // Start from reminders off, whatever an earlier run left.
  const reset = await page.request.put("/api/reminders", {
    data: { workout_at: null, logging_at: null },
    headers: { Origin: new URL(page.url()).origin },
  });
  expect(reset.ok()).toBe(true);
  return page;
}

test("Reminders start off, and each time turns on, changes and stays", async ({ browser }) => {
  const page = await open(browser, { iphone: true, standalone: true, permission: "default" });
  await page.goto("/you");
  const row = page.getByRole("link", { name: /Reminders/ });
  await expect(row).toContainText("Off");
  await row.click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Reminders");
  const workout = page.getByRole("switch", { name: "Workout reminder" });
  const logging = page.getByRole("switch", { name: "Logging reminder" });
  await expect(workout).not.toBeChecked();
  await expect(logging).not.toBeChecked();
  await shot(page, "reminders-off");

  // A change is saved once the PUT that carries it is answered; any PUT could
  // be an earlier change's.
  const savedAs = (workoutAt: string, loggingAt: string | null) =>
    page.waitForResponse((r) => {
      if (!r.url().endsWith("/api/reminders") || r.request().method() !== "PUT") return false;
      const body = r.request().postDataJSON();
      return r.ok() && body.workout_at === workoutAt && body.logging_at === loggingAt;
    });
  const saved = savedAs("18:00", null);
  await workout.click();
  await expect(page.getByLabel("Workout reminder time")).toHaveValue("18:00");
  await saved;
  // The time changes while the logging reminder may still be saving: the
  // later change is the one kept.
  await logging.click();
  await expect(page.getByLabel("Logging reminder time")).toHaveValue("20:30");
  const changed = savedAs("17:30", "20:30");
  await page.getByLabel("Workout reminder time").fill("17:30");
  await changed;

  await page.reload();
  await expect(page.getByLabel("Workout reminder time")).toHaveValue("17:30");
  await expect(page.getByLabel("Logging reminder time")).toHaveValue("20:30");
  await page.goto("/you");
  await expect(page.getByRole("link", { name: /Reminders/ })).toContainText(
    "Workout 5:30 pm · Logging 8:30 pm",
  );
  await page.close();
});

test("Allow notifications registers this device, and it can be turned off", async ({ browser }) => {
  const page = await open(browser, { iphone: true, standalone: true, permission: "default" });
  await page.goto("/you/reminders");
  const allow = page.getByRole("button", { name: "Allow notifications" });
  await expect(allow).toBeVisible();
  await shot(page, "notifications-off");
  const registered = page.waitForResponse(
    (r) => r.url().endsWith("/api/push-devices") && r.status() === 200,
  );
  await allow.click();
  await registered;
  await expect(page.getByText("On.", { exact: true })).toBeVisible();
  await shot(page, "notifications-on");

  const removed = page.waitForResponse(
    (r) => r.url().includes("/api/push-devices/") && r.status() === 204,
  );
  await page.getByRole("button", { name: "Turn off on this device" }).click();
  await removed;
  await expect(allow).toBeVisible();
  await page.close();
});

test("Blocked, and a Safari tab on iPhone, say what to do", async ({ browser }) => {
  const blocked = await open(browser, { iphone: true, standalone: true, permission: "denied" });
  await blocked.goto("/you/reminders");
  await expect(blocked.getByText(/Settings › Notifications › Koach/)).toBeVisible();
  await expect(blocked.getByRole("button", { name: "Allow notifications" })).toHaveCount(0);
  await shot(blocked, "notifications-blocked");
  await blocked.close();

  test.skip(test.info().project.name !== "phone", "the Home Screen state is iPhone only");
  const tab = await open(browser, { iphone: true, standalone: false, permission: "default" });
  await tab.goto("/you/reminders");
  await expect(tab.getByText(/Add to Home Screen/)).toBeVisible();
  await shot(tab, "notifications-home-screen");
  await tab.close();
});
