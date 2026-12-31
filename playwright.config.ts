import { existsSync } from "node:fs";
import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:3100";
export default defineConfig({
  testDir: "./qa/browser",
  workers: 1,
  reporter: process.env.GITHUB_ACTIONS ? [["github"], ["list"]] : "list",
  retries: 0,
  timeout: 120000,
  expect: { timeout: 10000 },
  forbidOnly: true,
  use: {
    actionTimeout: 20000,
    baseURL,
    launchOptions: { executablePath: existsSync("/usr/bin/chromium") ? "/usr/bin/chromium" : undefined },
    reducedMotion: "reduce",
  },
  webServer: {
    command:
      "scripts/run test -m uvicorn zooffer.main:app --port 3100 --no-proxy-headers --no-access-log --log-level warning",
    url: `${baseURL}/ready`,
    reuseExistingServer: false,
  },
});
