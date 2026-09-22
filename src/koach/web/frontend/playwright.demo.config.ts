import { defineConfig } from "@playwright/test";

const outputDir = process.env.KOACH_DEMO_OUTPUT_DIR ?? "test-results-demo";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 300_000,
  reporter: "line",
  outputDir,
  use: {
    baseURL: "http://127.0.0.1:8000",
    timezoneId: "America/Los_Angeles",
    trace: "retain-on-failure",
    video: { mode: "on", size: { width: 1440, height: 900 } },
    viewport: { width: 1440, height: 900 },
  },
  webServer: {
    command:
      "cd ../../../.. && uv run alembic upgrade head && ENV=test OIDC_CALLBACK_URL=http://127.0.0.1:8000/auth/callback uv run uvicorn koach.app:app --host 127.0.0.1 --port 8000 --no-access-log",
    url: "http://127.0.0.1:8000/healthz",
    reuseExistingServer: false,
    timeout: 120_000,
  },
  projects: [{ name: "demo" }],
});
