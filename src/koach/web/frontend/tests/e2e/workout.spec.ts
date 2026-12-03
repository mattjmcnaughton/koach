import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// The live workout (T74): Start workout on Today, a tick per set that saves
// at once, a value off the plan in honey, the prompt a range asks for, a
// reload that resumes, and Finish. Synthetic data only.

const zone = "America/New_York";
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());

async function newPage(browser: Browser) {
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
  });
}

async function freshUser(browser: Browser): Promise<Page> {
  const user = `workout-${test.info().project.name}`;
  const first = await newPage(browser);
  await signInAs(first, user);
  await expect(first).toHaveURL(/\/today$/);
  const erased = await first.request.post("/api/delete-all-my-data", {
    headers: { Origin: new URL(first.url()).origin },
  });
  expect(erased.ok()).toBe(true);
  await first.close();
  const page = await newPage(browser);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  return page;
}

async function api(page: Page, method: "post" | "patch", path: string, data: object) {
  const origin = new URL(page.url()).origin;
  const response = await page.request[method](path, { data, headers: { Origin: origin } });
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

test("Live workout: start, tick, resume after a reload, finish", async ({ browser }) => {
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const library = new Map<string, string>(
    (await (await page.request.get("/api/exercises")).json()).exercises.map(
      (e: { name: string; id: string }) => [e.name, e.id],
    ),
  );
  const target = (reps: [number, number], lb: string) => ({
    reps_min: reps[0],
    reps_max: reps[1],
    load: { value: lb, unit: "lb" },
    rest_seconds: 90,
  });
  await api(page, "post", "/api/planned-workouts", {
    id: crypto.randomUUID(),
    local_date: today,
    name: "Upper A",
    activity_type: "strength",
    exercises: [
      { exercise_id: library.get("Bench press"), sets: [1, 2].map(() => target([5, 5], "175")) },
      { exercise_id: library.get("Chin-up"), sets: [target([4, 6], "0")] },
    ],
  });
  await page.goto("/today");
  const card = page.getByRole("article", { name: "Upper A" });
  await card.getByRole("button", { name: "▶︎ Start workout" }).click();
  await expect(page).toHaveURL(/\/workout$/);
  await expect(page.getByRole("heading", { name: "Upper A" })).toBeVisible();

  // The next set leads, full screen: no tabs on a phone, and Record set saves it.
  const next = (set: string) => page.getByRole("article", { name: `Next: ${set}` });
  const record = (set: string) => next(set).getByRole("button", { name: /^Record set/ });
  await expect(next("Bench press set 1")).toContainText("Set 1 of 2");
  if (test.info().project.name === "phone") {
    await expect(page.getByRole("navigation", { name: "Main" })).toBeHidden();
  }
  await record("Bench press set 1").click();
  await expect(page.getByRole("button", { name: "Untick Bench press set 1" })).toBeVisible();
  await expect(page.getByText("Rest · next: Bench press set 2")).toBeVisible();
  // Set 2 at 4 reps reads in honey once done.
  await next("Bench press set 2")
    .getByRole("textbox", { name: "Bench press set 2 reps" })
    .fill("4");
  await record("Bench press set 2").click();
  await expect(page.getByRole("button", { name: "Change Bench press set 2" })).toContainText(
    "175 lb × 4",
  );
  await expect(
    page.getByRole("button", { name: "Change Bench press set 2" }).getByText("175 lb × 4"),
  ).toHaveClass(/text-honey/);
  // A range is never guessed: recording it blank asks.
  await record("Chin-up set 1").click();
  await expect(page.getByText("The plan says 4–6: how many did you do?")).toBeVisible();
  await expect(page.getByRole("button", { name: "Untick Chin-up set 1" })).toHaveCount(0);

  // A reload resumes the same sets from the server.
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Untick Bench press set 2" })).toBeVisible();
  await page.getByRole("button", { name: "Change Bench press set 2" }).click();
  const reps = page.getByRole("textbox", { name: "Bench press set 2 reps" });
  await expect(reps).toHaveValue("4");
  // A − or + on a done set saves at once, and a reload keeps it.
  const saved = () =>
    page.waitForResponse((r) => r.request().method() === "PUT" && /\/sets\//.test(r.url()));
  const less = saved();
  await page.getByRole("button", { name: "Less Bench press set 2 reps" }).click();
  expect((await less).ok()).toBe(true);
  await page.reload();
  await expect(page.getByRole("button", { name: "Change Bench press set 2" })).toContainText(
    "175 lb × 3",
  );
  await page.getByRole("button", { name: "Change Bench press set 2" }).click();
  const more = saved();
  await page.getByRole("button", { name: "More Bench press set 2 reps" }).click();
  expect((await more).ok()).toBe(true);
  await expect(reps).toHaveValue("4");
  // Today holds nothing of it yet but Resume.
  await page.goto("/today");
  await expect(card).toContainText("In progress");
  await expect(card).not.toContainText("Partly done");
  await card.getByRole("button", { name: "▶︎ Resume workout" }).click();

  await page.getByRole("button", { name: "Finish" }).click();
  const finish = page.getByRole("dialog", { name: "Finish Upper A" });
  await expect(finish).toContainText("5, 4 @ 175");
  await expect(finish).toContainText("bench press set 2 came in under its 5");
  await finish.getByRole("button", { name: "Save workout" }).click();
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByText("Upper A saved · plan marked Partly done")).toBeVisible();
  await expect(card).toContainText("Partly done");
});
