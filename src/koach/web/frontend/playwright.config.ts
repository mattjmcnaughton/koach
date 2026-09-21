import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.BASE_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "line",
  outputDir: "test-results",
  use: {
    baseURL,
    timezoneId: "America/Los_Angeles",
    trace: "retain-on-failure",
    video: "retain-on-failure",
  },
  webServer: process.env.BASE_URL
    ? undefined
    : {
        command:
          "cd ../../../.. && uv run alembic upgrade head && ENV=test OIDC_CALLBACK_URL=http://127.0.0.1:8000/auth/callback uv run uvicorn koach.app:app --host 127.0.0.1 --port 8000 --no-access-log",
        url: "http://127.0.0.1:8000/healthz",
        reuseExistingServer: false,
        timeout: 120_000,
      },
  projects: [
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"] },
    },
    {
      name: "mobile",
      use: { ...devices["iPhone 13"] },
    },
  ],
});
