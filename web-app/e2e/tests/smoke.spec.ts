import { test, expect, type Page } from '@playwright/test'

// Collect things that should never happen on a healthy page.
function watchForProblems(page: Page) {
  const problems: string[] = []
  page.on('pageerror', (err) => problems.push(`pageerror: ${err.message}`))
  page.on('response', (res) => {
    if (res.status() >= 500) problems.push(`HTTP ${res.status()} ${res.url()}`)
  })
  return problems
}

test('login page renders', async ({ page }) => {
  const problems = watchForProblems(page)
  await page.goto('/login')
  await expect(page.getByRole('button', { name: /log in/i }).first()).toBeVisible()
  await expect(page.locator('input[type="email"]')).toBeVisible()
  expect(problems).toEqual([])
})

test('public pages load without errors', async ({ page }) => {
  const problems = watchForProblems(page)
  await page.goto('/main')
  await expect(page.locator('body')).not.toBeEmpty()
  await page.goto('/contact-us')
  await expect(page.locator('body')).toContainText(/contact/i)
  await page.goto('/terms')
  await expect(page.locator('body')).toContainText(/terms/i)
  expect(problems).toEqual([])
})

test('new user can sign up, accept terms and reach the app', async ({ page }) => {
  const problems = watchForProblems(page)
  // resend.dev addresses are Resend's sanctioned test inboxes, so welcome emails never bounce.
  const email = `delivered+e2e-${Date.now()}@resend.dev`

  await page.goto('/register')
  await page.locator('#register-first-name').fill('E2E')
  await page.locator('#register-last-name').fill('Tester')
  await page.locator('#register-email').fill(email)
  await page.locator('#register-password').fill('E2e-test-pass-123')
  await page.getByRole('button', { name: /create account/i }).click()

  // Sign Up -> Terms -> app
  await expect(page.getByRole('button', { name: /accept terms of use/i })).toBeVisible()
  await page.getByRole('button', { name: /accept terms of use/i }).click()
  await expect(page).toHaveURL(/\/main/)
  await expect(page.locator('body')).not.toBeEmpty()

  expect(problems).toEqual([])
})
