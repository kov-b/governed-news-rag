// npm test                               the page with recorded answers, in seconds
// SITE=http://localhost:8080 npm test    the real container, with a stand-in for Claude (tests/browser/container.spec.js)
import { defineConfig, devices } from "@playwright/test";

const site = process.env.SITE;
const port = 18080;

export default defineConfig({
  testDir: "tests/browser",
  testMatch: site ? "container.spec.js" : ["page.spec.js", "mine.spec.js", "accessible.spec.js"],
  outputDir: "test-results",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  // a test that passes only the second time is a fault to find, not to hide
  retries: 0,
  timeout: site ? 90_000 : 15_000,
  expect: { timeout: site ? 45_000 : 5_000 },
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: {
    ...devices["Desktop Chrome"],
    viewport: { width: 1366, height: 850 },
    baseURL: site ?? `http://127.0.0.1:${port}`,
    // everything here is on this computer
    launchOptions: { args: ["--no-proxy-server"] },
    trace: "retain-on-failure",
  },
  ...(!site && {
    webServer: { command: "node tests/browser/server.js", env: { PORT: String(port) }, port, reuseExistingServer: false },
  }),
});
