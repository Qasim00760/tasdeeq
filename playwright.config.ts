import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 120000,
  use: {
    baseURL: "http://127.0.0.1:5173",
    launchOptions: {
      executablePath: process.env.CHROMIUM_PATH || undefined,
      args: ["--disable-dev-shm-usage"],
    },
  },
  webServer: [
    {
      command: "python -m uvicorn app.main:app --no-access-log",
      url: "http://127.0.0.1:8000/api/v1/health",
      env: { LOCAL_FILES: "true", PROVIDER: "fake", PRIVATE_PROVIDER: "local" },
    },
    {
      command: "python -m app.worker",
      wait: { stdout: /Worker ready/ },
      env: { LOCAL_FILES: "true", PROVIDER: "fake", PRIVATE_PROVIDER: "local", PYTHONUNBUFFERED: "1" },
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --strictPort",
      url: "http://127.0.0.1:5173",
    },
  ],
});
