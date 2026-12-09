import { type Browser, type Page, expect, test } from "@playwright/test";
import { signInAs } from "./keycloak";

// The live workout (T74): Start workout on Today, each exercise a table with a
// tick per set that saves at once, a value off the plan in honey, the prompt a
// range asks for, a reload that resumes, a done set changed in place, a set
// marked as a warm-up and back, History, and Finish; and notes on an exercise
// and on the workout, shown again next time. Synthetic data only.

const zone = "America/New_York";
const today = new Intl.DateTimeFormat("en-CA", { timeZone: zone }).format(new Date());

// E2E_VIDEO records the phone run, for the ticket's video.
async function newPage(browser: Browser, video = false) {
  const size = { width: 390, height: 844 };
  const record = video && process.env.E2E_VIDEO && test.info().project.name === "phone";
  return browser.newPage({
    storageState: { cookies: [], origins: [] },
    timezoneId: zone,
    locale: "en-US",
    ...(record
      ? { viewport: size, recordVideo: { dir: test.info().outputPath("video"), size } }
      : {}),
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
  const page = await newPage(browser, true);
  await signInAs(page, user);
  await expect(page).toHaveURL(/\/today$/);
  return page;
}

async function api(page: Page, method: "post" | "patch" | "put", path: string, data: object) {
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
  await card.getByRole("button", { name: "Start workout" }).click();
  await expect(page).toHaveURL(/\/workout$/);
  await expect(page.getByRole("heading", { name: "Upper A" })).toBeVisible();

  // Each exercise is a table: a tick per row saves it, every value is typed in place.
  const table = (name: string) => page.getByRole("region", { name });
  const bench = table("Bench press");
  await expect(bench.getByRole("table", { name: "Bench press sets" })).toBeVisible();
  if (test.info().project.name === "phone") {
    await expect(page.getByRole("navigation", { name: "Main" })).toBeHidden();
  }
  await bench.getByRole("button", { name: "Tick Bench press set 1" }).click();
  await expect(bench.getByRole("button", { name: "Untick Bench press set 1" })).toBeVisible();
  await expect(page.getByText("Rest · next: Bench press set 2")).toBeVisible();
  // Set 2 at 4 reps reads in honey once done.
  await bench.getByRole("textbox", { name: "Bench press set 2 reps" }).fill("4");
  await bench.getByRole("button", { name: "Tick Bench press set 2" }).click();
  await expect(bench.getByRole("button", { name: "Untick Bench press set 2" })).toBeVisible();
  await expect(bench.getByRole("textbox", { name: "Bench press set 2 reps" })).toHaveClass(
    /text-honey/,
  );
  // A range is never guessed: ticking it blank asks.
  await table("Chin-up").getByRole("button", { name: "Tick Chin-up set 1" }).click();
  await expect(page.getByText("The plan says 4–6: how many did you do?")).toBeVisible();
  await expect(page.getByRole("button", { name: "Untick Chin-up set 1" })).toHaveCount(0);

  // A reload resumes the same sets from the server.
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await page.reload();
  await expect(bench.getByRole("button", { name: "Untick Bench press set 2" })).toBeVisible();
  const reps = bench.getByRole("textbox", { name: "Bench press set 2 reps" });
  await expect(reps).toHaveValue("4");
  // A done set changes in place: leaving the field saves it, and a reload keeps it.
  const saved = () =>
    page.waitForResponse((r) => r.request().method() === "PUT" && /\/sets\//.test(r.url()));
  let put = saved();
  await reps.fill("3");
  await reps.blur();
  expect((await put).ok()).toBe(true);
  await page.reload();
  await expect(reps).toHaveValue("3");
  // A set's mark opens its options.
  const option = async (set: string, item: string) => {
    await bench.getByRole("button", { name: `Bench press ${set}: options` }).click();
    await page.getByRole("menuitem", { name: item }).click();
  };
  // A warm-up is marked as one: set 1 becomes W1, and set 2 is now set 1.
  put = saved();
  await option("set 1", "Make it a warm-up");
  expect((await put).request().postDataJSON().set_type).toBe("warm_up");
  await expect(bench.getByRole("button", { name: "Untick Bench press warm-up 1" })).toBeVisible();
  await expect(bench.getByRole("textbox", { name: "Bench press set 1 reps" })).toHaveValue("3");
  put = saved();
  await option("warm-up 1", "Make it a working set");
  expect((await put).request().postDataJSON().set_type).toBe("working");
  await expect(bench.getByRole("button", { name: "Untick Bench press set 2" })).toBeVisible();

  // Delete set 1: the server forgets it, and set 2 (3 reps) is now set 1.
  const deleted = page.waitForResponse((r) => r.request().method() === "DELETE");
  await option("set 1", "Delete set");
  expect((await deleted).ok()).toBe(true);
  await expect(bench.getByRole("textbox", { name: "Bench press set 1 reps" })).toHaveValue("3");
  await expect(bench.getByRole("button", { name: /Bench press set 2/ })).toHaveCount(0);
  // Undo puts it back as it was, under its own ID.
  put = saved();
  await page.getByRole("button", { name: "Undo" }).click();
  expect((await put).request().postDataJSON()).toMatchObject({ reps: 5, set_type: "working" });
  await expect(bench.getByRole("textbox", { name: "Bench press set 1 reps" })).toHaveValue("5");
  await expect(bench.getByRole("textbox", { name: "Bench press set 2 reps" })).toHaveValue("3");
  await expect(page.getByRole("button", { name: "Undo" })).toBeHidden({ timeout: 10_000 });
  // A whole exercise leaves today's session, never the plan; Undo brings it back.
  await page.getByRole("button", { name: "More for Chin-up" }).click();
  await page.getByRole("menuitem", { name: "Remove from today" }).click();
  await expect(table("Chin-up")).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(table("Chin-up").getByRole("button", { name: "Tick Chin-up set 1" })).toBeVisible();
  // Removed for good, it stays out after a reload.
  await page.getByRole("button", { name: "More for Chin-up" }).click();
  await page.getByRole("menuitem", { name: "Remove from today" }).click();
  await page.reload();
  await expect(bench.getByRole("button", { name: "Untick Bench press set 2" })).toBeVisible();
  await expect(table("Chin-up")).toHaveCount(0);
  // History opens the exercise's chart and recent sessions; none are finished yet.
  await bench.getByRole("button", { name: "History" }).click();
  await expect(bench.getByText("No finished sessions of Bench press yet.")).toBeVisible();
  await expect(bench.getByText("Estimated 1RM", { exact: true })).toBeVisible();
  // Cues opens Koach's form cues; an edit replaces them with the person's own.
  await bench.getByRole("button", { name: "Bench press form cues" }).click();
  const cues = bench.getByRole("list", { name: "Bench press form cues" });
  await expect(cues.getByRole("listitem")).toHaveText([
    "1Shoulder blades back and down",
    "2Feet planted, bar to mid-chest",
    "3Press up and slightly back",
  ]);
  await expect(bench.getByText("Koach's cues")).toBeVisible();
  await bench.getByRole("button", { name: "Edit cues for Bench press" }).click();
  await bench.getByRole("button", { name: "Remove cue 3" }).click();
  await bench.getByRole("button", { name: "Add a cue" }).click();
  await bench.getByRole("textbox", { name: "Cue 3" }).fill("Wrists stacked over elbows");
  await bench.getByRole("button", { name: "Save cues" }).click();
  await expect(cues.getByRole("listitem").nth(2)).toHaveText("3Wrists stacked over elbows");
  await expect(bench.getByText("Your cues")).toBeVisible();
  await bench.getByRole("button", { name: "Edit cues for Bench press" }).click();
  await bench.getByRole("button", { name: "Use Koach's cues" }).click();
  await expect(cues.getByRole("listitem").nth(2)).toHaveText("3Press up and slightly back");
  // Today holds nothing of it yet but Resume.
  await page.goto("/today");
  await expect(card).toContainText("In progress");
  await expect(card).not.toContainText("Partly done");
  await card.getByRole("button", { name: "Resume workout" }).click();

  await page.getByRole("button", { name: "Finish" }).click();
  const finish = page.getByRole("dialog", { name: "Finish Upper A" });
  await expect(finish).toContainText("5, 3 @ 175");
  await expect(finish).toContainText("bench press set 2 came in under its 5");
  // Effort runs 1–10, so an easy session can be rated too.
  const efforts = finish.getByRole("button", { name: /^Effort \d+$/ });
  await expect(efforts).toHaveCount(10);
  await expect(efforts.first()).toHaveAccessibleName("Effort 1");
  await finish.getByRole("button", { name: "Effort 4" }).click();
  await expect(finish.getByRole("button", { name: "Effort 4" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await finish.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-finish.png`),
  });
  const finished = page.waitForResponse((r) => r.url().includes("/finish"));
  await finish.getByRole("button", { name: "Save workout" }).click();
  expect((await finished).request().postDataJSON().effort).toBe(4);
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByText("Upper A saved · plan marked Partly done")).toBeVisible();
  await expect(card).toContainText("Partly done");
  // Closing the page finishes its video.
  await page.close();
});

test("Notes: last time's note on an exercise, today's saved in place, one on Finish", async ({
  browser,
}) => {
  const page = await freshUser(browser);
  await api(page, "patch", "/api/profile", { time_zone: zone, units: "us" });
  const library = new Map<string, string>(
    (await (await page.request.get("/api/exercises")).json()).exercises.map(
      (e: { name: string; id: string }) => [e.name, e.id],
    ),
  );
  const bench = library.get("Bench press");
  const earlier = new Date(Date.now() - 3 * 864e5).toLocaleDateString("en-CA", { timeZone: zone });
  const last = crypto.randomUUID();
  await api(page, "post", "/api/training-sessions", {
    id: last,
    local_date: earlier,
    activity_type: "strength",
    sets: [{ exercise_id: bench, reps: 5, load: { value: "175", unit: "lb" } }],
  });
  await api(page, "put", `/api/training-sessions/${last}/exercise-notes/${bench}`, {
    note: "Left elbow ached at the bottom. Try a closer grip.",
  });
  const live = crypto.randomUUID();
  await api(page, "post", "/api/training-sessions/start", {
    id: live,
    local_date: today,
    activity_type: "strength",
  });
  await api(page, "put", `/api/training-sessions/${live}/sets/${crypto.randomUUID()}`, {
    exercise_id: bench,
    reps: 5,
    load: { value: "175", unit: "lb" },
  });
  await page.goto("/workout");
  const card = page.getByRole("region", { name: "Bench press" });
  // Last time's note sits above the table, so it's read before the first set.
  await expect(card.getByText("Your note last time")).toBeVisible();
  await expect(card).toContainText("Left elbow ached at the bottom. Try a closer grip.");

  // Today's note: + Note opens a field that saves when it's left.
  await card.getByRole("button", { name: "Note" }).click();
  const field = card.getByRole("textbox", { name: "Bench press note" });
  await expect(field).toBeFocused();
  await field.fill("Closer grip: elbow fine");
  const saved = page.waitForResponse((r) => r.url().includes("/exercise-notes/"));
  await field.blur();
  expect((await saved).request().postDataJSON()).toEqual({ note: "Closer grip: elbow fine" });
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await page.reload();
  await expect(field).toHaveValue("Closer grip: elbow fine");
  await expect(card.getByRole("button", { name: "Note", exact: true })).toHaveCount(0);

  // History lists past notes under the sets.
  await card.getByRole("button", { name: "History" }).click();
  await expect(card.getByRole("list", { name: "Bench press notes" })).toContainText(
    "Left elbow ached at the bottom",
  );
  await card.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-notes.png`),
  });

  // Finish takes a note on the workout as a whole, beside effort.
  await page.getByRole("button", { name: "Finish" }).click();
  const finish = page.getByRole("dialog", { name: /^Finish/ });
  await finish.getByRole("button", { name: "Effort 7" }).click();
  await finish.getByRole("textbox", { name: "Note on the workout" }).fill("Short on sleep");
  await finish.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-finish-note.png`),
  });
  const finished = page.waitForResponse((r) => r.url().includes("/finish"));
  await finish.getByRole("button", { name: "Save workout" }).click();
  expect((await finished).request().postDataJSON()).toMatchObject({
    effort: 7,
    note: "Short on sleep",
  });
  await expect(page).toHaveURL(/\/today$/);
  const done = await (await page.request.get(`/api/training-sessions/${live}`)).json();
  expect(done.note).toBe("Short on sleep");
  expect(done.exercise_notes).toEqual([{ exercise_id: bench, note: "Closer grip: elbow fine" }]);
  await page.close();
});
