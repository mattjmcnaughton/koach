import { defineConfig } from "@playwright/test";
import baseConfig from "./playwright.config";

const outputDir = process.env.KOACH_DEMO_OUTPUT_DIR ?? "test-results-demo";

export default defineConfig({
  ...baseConfig,
  timeout: 300_000,
  outputDir,
  use: {
    ...baseConfig.use,
    video: { mode: "on", size: { width: 1440, height: 900 } },
    viewport: { width: 1440, height: 900 },
  },
  projects: [{ name: "demo" }],
});
