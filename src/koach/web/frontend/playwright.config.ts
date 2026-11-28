import { defineConfig } from "@playwright/test";

// Screens are checked at iPhone size against the backend serving the production
// build (TDD section 10). Run `pnpm exec playwright test` from this directory.
// PLAYWRIGHT_CHROMIUM sets a Chromium binary when Playwright's own is not installed.
const port = 8765;

export default defineConfig({
  testDir: "tests/e2e",
  // node_modules is git-ignored, so test output never shows up as untracked files.
  outputDir: "node_modules/.cache/playwright",
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    browserName: "chromium",
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 3,
    isMobile: true,
    hasTouch: true,
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM },
  },
  webServer: {
    command: `pnpm run build && cd ../../../.. && uv run uvicorn koach.app:app --port ${port}`,
    url: `http://127.0.0.1:${port}/healthz`,
    reuseExistingServer: !process.env.CI,
    timeout: 180_000,
  },
});
