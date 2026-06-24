import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  timeout: 90000,
  use: {
    baseURL: 'http://localhost:5173',
    screenshot: 'only-on-failure',
    // 用系统已装的 Chrome,绕开 playwright 自带 chromium 下载(本机受管控,CDN 下载不稳)
    channel: 'chrome',
    headless: true,
  },
  webServer: {
    command: 'npx vite --host',
    port: 5173,
    reuseExistingServer: true,
  },
});
