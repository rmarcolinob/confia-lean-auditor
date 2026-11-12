// @ts-check
const { defineConfig } = require("@playwright/test");

const PORT = process.env.CONFIA_E2E_PORT || "8765";

module.exports = defineConfig({
  testDir: "./specs",
  // Specs share one seeded runtime and some build on each other's state.
  fullyParallel: false,
  workers: 1,
  // A real Lean audit takes 10–60 s.
  timeout: 240_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    channel: process.env.CONFIA_E2E_BROWSER_CHANNEL || "chrome",
    viewport: { width: 1366, height: 900 },
    locale: "pt-BR",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: {
    command: "bash serve.sh",
    url: `http://127.0.0.1:${PORT}/health`,
    reuseExistingServer: false,
    timeout: 60_000,
    env: { CONFIA_E2E_PORT: PORT },
  },
});
