import { defineConfig } from "@playwright/test";

// Screens are checked at iPhone size against the backend serving the production
// build (TDD section 10). Run `pnpm exec playwright test` from this directory.
// PLAYWRIGHT_CHROMIUM sets a Chromium binary when Playwright's own is not installed.
const port = 8765;
const origin = `http://127.0.0.1:${port}`;
// Screens need a signed-in User: the setup project signs in through Keycloak
// (docker compose up keycloak) once and saves the cookie here.
export const signedInState = "node_modules/.cache/playwright/signed-in.json";

export default defineConfig({
  testDir: "tests/e2e",
  // node_modules is git-ignored, so test output never shows up as untracked files.
  outputDir: "node_modules/.cache/playwright",
  use: {
    baseURL: origin,
    browserName: "chromium",
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM },
    // CI uploads these from outputDir when e2e fails (ci.yml).
    trace: process.env.CI ? "retain-on-failure" : "off",
    // Sheets open without their 0.26 s rise (index.css honours reduced motion),
    // so a tap lands where the control will stay, not where it was mid-rise.
    // This also applies to pages from browser.newPage().
    contextOptions: { reducedMotion: "reduce" },
  },
  // The iPhone is the primary layout; every check also runs in a desktop browser.
  projects: [
    { name: "sign in", testMatch: /sign-in\.setup\.ts/ },
    {
      name: "phone",
      dependencies: ["sign in"],
      use: {
        storageState: signedInState,
        viewport: { width: 390, height: 844 },
        deviceScaleFactor: 3,
        isMobile: true,
        hasTouch: true,
      },
    },
    {
      name: "desktop",
      dependencies: ["sign in"],
      use: {
        storageState: signedInState,
        viewport: { width: 1440, height: 900 },
        deviceScaleFactor: 2,
      },
    },
  ],
  // Koach with T63's fake Open-Meteo, so no browser test reaches the real one.
  // Playwright's request client (page.request, route.fetch) keeps idle
  // connections open and reuses them; uvicorn closed them after 5 s, and a
  // request sent as one closed failed with ECONNRESET. Kept longer than a run.
  webServer: {
    command: `pnpm run build && cd ../../../.. && uv run uvicorn tests.e2e.fake_open_meteo:app --port ${port} --timeout-keep-alive 3600`,
    url: `http://127.0.0.1:${port}/healthz`,
    reuseExistingServer: !process.env.CI,
    timeout: 180_000,
    // DATABASE_URL names a migrated database; the allowlist holds the
    // synthetic Keycloak Users that may sign in.
    env: {
      ...process.env,
      PUBLIC_ORIGIN: origin,
      SIGN_UP_ALLOWLIST:
        process.env.SIGN_UP_ALLOWLIST ??
        [
          "ada@example.test",
          "grace@example.test",
          "erase-phone@example.test",
          "erase-desktop@example.test",
          "log-phone@example.test",
          "log-desktop@example.test",
          "food-phone@example.test",
          "food-desktop@example.test",
          "training-phone@example.test",
          "training-desktop@example.test",
          "templates-phone@example.test",
          "templates-desktop@example.test",
          "plans-phone@example.test",
          "plans-desktop@example.test",
          "maxes-phone@example.test",
          "maxes-desktop@example.test",
          "season-phone@example.test",
          "season-desktop@example.test",
          "progress-phone@example.test",
          "progress-desktop@example.test",
          "goals-phone@example.test",
          "goals-desktop@example.test",
          "talk-phone@example.test",
          "talk-desktop@example.test",
          "photo-phone@example.test",
          "photo-desktop@example.test",
          "week-phone@example.test",
          "week-desktop@example.test",
          "agent-phone@example.test",
          "agent-desktop@example.test",
          "today-phone@example.test",
          "today-desktop@example.test",
          "accept-phone@example.test",
          "accept-desktop@example.test",
          "calories-phone@example.test",
          "calories-desktop@example.test",
          "off-phone@example.test",
          "off-desktop@example.test",
          "offers-phone@example.test",
          "offers-desktop@example.test",
          "mcp-offers-phone@example.test",
          "mcp-offers-desktop@example.test",
          "outside-agents-phone@example.test",
          "outside-agents-desktop@example.test",
          "interview-phone@example.test",
          "interview-desktop@example.test",
          "connect-phone@example.test",
          "connect-desktop@example.test",
          "reflect-phone@example.test",
          "reflect-desktop@example.test",
          "programs-phone@example.test",
          "programs-desktop@example.test",
          "rules-phone@example.test",
          "rules-desktop@example.test",
          "suggest-phone@example.test",
          "suggest-desktop@example.test",
          "r2-phone@example.test",
          "r2-desktop@example.test",
          "workout-phone@example.test",
          "workout-desktop@example.test",
          "review-phone@example.test",
          "review-desktop@example.test",
          "chats-phone@example.test",
          "chats-desktop@example.test",
          "home-phone@example.test",
          "home-desktop@example.test",
          "weather-phone@example.test",
          "weather-desktop@example.test",
          "charts-phone@example.test",
          "charts-desktop@example.test",
          "reminders-phone@example.test",
          "reminders-desktop@example.test",
          "replies-phone@example.test",
          "replies-desktop@example.test",
          "splits-phone@example.test",
          "splits-desktop@example.test",
        ].join(","),
      // The fake OAuth client's metadata is served from loopback (R3 TDD 5.3);
      // test-only, and production refuses to start with it.
      OAUTH_ALLOW_LOOPBACK_METADATA: "true",
      // Never mint a real OpenRouter key from a test run (ADR 0007).
      OPENROUTER_MANAGEMENT_KEY: "",
    } as Record<string, string>,
  },
});
