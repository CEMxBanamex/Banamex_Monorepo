import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests/e2e-dev',
  timeout: 90000,
  expect: { timeout: 60000 },
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]],
  use: {
    baseURL: process.env.S334_WEB || 'https://data-steward-dev.vercel.app',
    browserName: 'chromium',
    serviceWorkers: 'block',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
})
