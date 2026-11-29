import { defineConfig, devices } from '@playwright/test'

// Staging only. Refuse to point the suite at production: it registers a fresh account.
const STAGING_URL = process.env.STAGING_URL || 'https://rep-staging-vercel.vercel.app'
if (/^https?:\/\/(www\.)?repsomething\.com/i.test(STAGING_URL)) {
  throw new Error('e2e tests create accounts and must never run against production. Use the staging URL.')
}

export default defineConfig({
  testDir: './tests',
  timeout: 60_000,
  expect: { timeout: 15_000 },
  retries: 1,
  workers: 1, // staging backend rate-limits /register (10/hr), so keep it gentle
  reporter: [['list']],
  use: {
    baseURL: STAGING_URL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    viewport: { width: 1280, height: 800 },
  },
  projects: [{ name: 'desktop-chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } } }],
})
