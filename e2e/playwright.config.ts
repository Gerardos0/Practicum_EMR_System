import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests run against a live stack: Postgres (migrated and seeded), the API, and the Vite app.
 * Defaults match local development. CI sets E2E_BASE_URL and E2E_API_URL.
 * Set E2E_CHROME_PATH to use an installed Chrome instead of Playwright's downloaded Chromium.
 */
export default defineConfig({
  testDir: "./tests",
  timeout: 120_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:5173",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    viewport: { width: 1366, height: 900 },
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1366, height: 900 },
        launchOptions: process.env.E2E_CHROME_PATH
          ? { executablePath: process.env.E2E_CHROME_PATH, args: ["--no-sandbox"] }
          : {},
      },
    },
  ],
});
