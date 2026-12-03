import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// Mile splits on Record run, Finish and Today's card. "Steady" is one rep of
// 5 mi @ 8:45–9:15/mi planned today, so its mile splits judge its pace: mile 4
// at 9:20 is honey and makes the suggestion Partly done, though the average
// (9:00) is inside the range. All data is synthetic.

const zone = "America/New_York";
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-${name}.png`),
  });
}

// E2E_VIDEO records the phone run, for the ticket's video; without it no
// ffmpeg is needed.
async function newPage(browser: Browser) {
  const phone = test.info().project.name === "phone";
  const size = { width: 390, height: 844 };
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
    ...(phone ? { viewport: size } : {}),
    ...(phone && process.env.E2E_VIDEO
      ? { recordVideo: { dir: test.info().outputPath("video"), size } }
      : {}),
  });
}

async function api(page: Page, method: "post" | "patch" | "get", path: string, data?: object) {
  const origin = new URL(page.url()).origin;
  const response = await page.request[method](path, { data, headers: { Origin: origin } });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

async function freshUser(browser: Browser): Promise<Page> {
  const user = `splits-${test.info().project.name}`;
  const first = await browser.newPage({ storageState: { cookies: [], origins: [] } });
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  await api(first, "post", "/api/delete-all-my-data");
  await first.close();
  const page = await newPage(browser);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  return page;
}

test("Record run takes mile splits; a slow mile is honey and shows on Finish and Today", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const { exercises } = await api(page, "get", "/api/exercises");
  const run = exercises.find((e: { name: string }) => e.name === "Run").id;
  await api(page, "post", "/api/planned-workouts", {
    id: crypto.randomUUID(),
    local_date: today,
    name: "Steady",
    activity_type: "run",
    exercises: [
      {
        exercise_id: run,
        sets: [
          {
            distance: { value: "5", unit: "mi" },
            pace: { min_seconds: "525", max_seconds: "555", unit: "mi" },
            label: "rep",
          },
        ],
      },
    ],
  });
  await page.reload();

  const card = page.getByRole("article", { name: "Steady" });
  await card.scrollIntoViewIfNeeded();
  await shot(page, "splits-card-planned");
  await card.getByRole("button", { name: "Record run" }).click();
  const sheet = page.getByRole("dialog", { name: "Record Steady" });
  const splits = sheet.getByRole("region", { name: "Mile splits" });
  // A row per whole mile of the plan.
  await expect(splits.getByRole("textbox", { name: /^Mile \d time$/ })).toHaveCount(5);
  for (const [i, time] of ["8:50", "8:50", "9:00", "9:20", "9:00"].entries()) {
    await splits.getByRole("textbox", { name: `Mile ${i + 1} time` }).pressSequentially(time);
  }
  await expect(splits.locator("[data-off-pace]")).toHaveCount(1);
  await expect(splits).toContainText("5 mi in 45:00 · 9:00/mi average");
  await splits.getByRole("textbox", { name: "Mile 4 time" }).scrollIntoViewIfNeeded();
  await shot(page, "splits-record");

  await sheet.getByRole("button", { name: "Finish" }).click();
  const finish = page.getByRole("dialog", { name: "Finish Steady" });
  await expect(finish.getByText("Koach suggests “Partly done”: mile 4 ran 9:20/mi")).toBeVisible();
  await expect(finish.getByLabel("Mile splits")).toContainText("8:50 · 8:50 · 9:00 · 9:20 · 9:00");
  await shot(page, "splits-finish");
  await finish.getByRole("button", { name: "Save workout" }).click();
  await expect(finish).toBeHidden();

  await expect(card).toContainText("Partly done");
  const line = card.getByLabel("Mile splits");
  await expect(line).toContainText("8:50 · 8:50 · 9:00 · 9:20 · 9:00");
  await expect(line.locator("[data-off-pace]")).toHaveText("9:20");
  await card.scrollIntoViewIfNeeded();
  await page.waitForTimeout(400);
  await shot(page, "splits-card-recorded");
  await page.close();
});
