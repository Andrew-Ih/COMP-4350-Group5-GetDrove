import { defineConfig, devices } from "@playwright/test";

/**
 * Browser flow tests (#435): the main flows clicked through in Chromium against the web app
 * built in mock mode, so they need no services, Stripe or seed and run on every pull request.
 * Start the app with `bash build-mock-app.sh` first (see README.md); with FLOWS_BASE_URL set,
 * they run against that address instead.
 */
const port = 3100;

export default defineConfig({
  testDir: ".",
  testMatch: "*.flow.ts",
  timeout: 90_000,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "flows-report" }]],
  outputDir: "flows-results",
  use: {
    baseURL: process.env.FLOWS_BASE_URL ?? `http://127.0.0.1:${port}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    // MapLibre needs WebGL; headless Chromium draws it in software with SwiftShader.
    launchOptions: { args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] },
  },
  projects: [{ name: "flows", use: { ...devices["Desktop Chrome"] } }],
  webServer: process.env.FLOWS_BASE_URL
    ? undefined
    : {
        // The standalone server build-mock-app.sh made: the app with the mock API built in.
        command: "node ../web/.next/standalone/server.js",
        env: { PORT: String(port), HOSTNAME: "127.0.0.1" },
        url: `http://127.0.0.1:${port}/login`,
        reuseExistingServer: !process.env.CI,
        timeout: 60_000,
      },
});
