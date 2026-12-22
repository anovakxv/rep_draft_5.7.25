// Screenshots of web pages at phone and desktop widths, so a design change can be LOOKED AT
// before it ships. STAGING data only: it never talks to the production backend.
//
//   cd web-app/e2e
//   node shots.mjs --label before /main /login        (before editing)
//   node shots.mjs --label after  /main /login        (after editing)
//
// By default it starts its own Vite dev server from web-app/ with the API pointed at the STAGING
// backend (your web-app/.env points at PRODUCTION; this ignores it). API calls are relayed through
// Playwright, so staging's CORS rules (which don't allow localhost) don't matter.
// Any request to the production backend is blocked and makes the run fail.
//
// Options:
//   --label <name>    output folder name (default: "shots"), under e2e/screenshots/
//   --base <url>      shoot an already-running site instead, e.g. the staging site
//                     https://rep-staging-vercel.vercel.app (production is refused)
//   --no-login        don't sign in (public pages only)
//   --only mobile|desktop
//
// Signing in uses a throwaway STAGING account. It's created the first time and remembered in
// e2e/.shots-account.json (gitignored); or set SHOTS_EMAIL / SHOTS_PASSWORD to use your own.
import { chromium } from '@playwright/test'
import { spawn, execSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const WEB_APP = path.resolve(HERE, '..')
const STAGING_API = 'https://rep-staging-backend.onrender.com'
const PROD_HOSTS = /(rep-june2025\.onrender\.com|(^|\/\/|\.)repsomething\.com)/i
const PORT = 5199
const VIEWPORTS = {
  mobile: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 },
  desktop: { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 },
}

// ---- args ----
const args = process.argv.slice(2)
const opt = (name) => {
  const i = args.indexOf(name)
  if (i === -1) return undefined
  const v = args[i + 1]
  args.splice(i, 2)
  return v
}
const flag = (name) => {
  const i = args.indexOf(name)
  if (i === -1) return false
  args.splice(i, 1)
  return true
}
const label = (opt('--label') || 'shots').replace(/[^\w.-]/g, '_')
const base = opt('--base')
const only = opt('--only')
const noLogin = flag('--no-login')
// Git Bash turns "/main" into "C:/Program Files/Git/main"; undo that.
const pages = (args.length ? args : ['/main']).map((p) =>
  p.replace(/^[a-z]:[\\/].*?[\\/]git(?=[\\/])/i, '').replace(/\\/g, '/'),
)

if (base && PROD_HOSTS.test(base)) {
  console.error('Refusing: screenshots never run against production. Use localhost or the staging site.')
  process.exit(2)
}

// ---- dev server ----
let server = null
async function startServer() {
  const env = { ...process.env, VITE_API_BASE_URL: STAGING_API } // real env beats .env in Vite
  server = spawn('npx', ['vite', '--port', String(PORT), '--strictPort'], {
    cwd: WEB_APP,
    env,
    shell: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  let log = ''
  server.stdout.on('data', (d) => (log += d))
  server.stderr.on('data', (d) => (log += d))
  const url = `http://localhost:${PORT}`
  for (let i = 0; i < 180; i++) { // up to 90s: a cold start (dependency re-optimizing) can take ~20s
    try {
      const r = await fetch(url)
      if (r.ok) return url
    } catch {}
    await new Promise((r) => setTimeout(r, 500))
  }
  throw new Error(`Dev server didn't start on ${url}:\n${log.slice(-2000)}`)
}
function stopServer() {
  if (!server) return
  try {
    if (process.platform === 'win32') execSync(`taskkill /pid ${server.pid} /T /F`, { stdio: 'ignore' })
    else server.kill('SIGTERM')
  } catch {}
}

// ---- network: relay staging API, block prod ----
const problems = []
let inFlight = 0 // API calls still running, so a shot waits for data instead of loading skeletons
let lastApiActivity = Date.now()
async function settle(page) {
  const start = Date.now()
  await page.waitForTimeout(800)
  while (Date.now() - start < 20_000) {
    if (inFlight === 0 && Date.now() - lastApiActivity > 1200) break
    await page.waitForTimeout(250)
  }
  await page.waitForTimeout(600) // images and transitions
}
async function wireNetwork(context, origin) {
  await context.route(PROD_HOSTS, (route) => {
    problems.push(`BLOCKED production request: ${route.request().url()}`)
    return route.abort()
  })
  await context.route(`${STAGING_API}/**`, async (route) => {
    const req = route.request()
    const cors = {
      'access-control-allow-origin': origin,
      'access-control-allow-credentials': 'true',
      'access-control-allow-headers': req.headers()['access-control-request-headers'] || '*',
      'access-control-allow-methods': 'GET,POST,PUT,PATCH,DELETE,OPTIONS',
    }
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: cors })
    inFlight++
    lastApiActivity = Date.now()
    try {
      const res = await route.fetch()
      return await route.fulfill({ response: res, headers: { ...res.headers(), ...cors } })
    } catch {
      return route.abort().catch(() => {})
    } finally {
      inFlight--
      lastApiActivity = Date.now()
    }
  })
}

// ---- staging account ----
const ACCOUNT_FILE = path.join(HERE, '.shots-account.json')
function savedAccount() {
  if (process.env.SHOTS_EMAIL && process.env.SHOTS_PASSWORD)
    return { email: process.env.SHOTS_EMAIL, password: process.env.SHOTS_PASSWORD }
  if (existsSync(ACCOUNT_FILE)) return JSON.parse(readFileSync(ACCOUNT_FILE, 'utf8'))
  return null
}

async function signIn(page, origin) {
  let acct = savedAccount()
  if (acct) {
    await page.goto(`${origin}/login`)
    await page.locator('input[type="email"]').fill(acct.email)
    await page.locator('input[type="password"]').fill(acct.password)
    await page.getByRole('button', { name: /log in/i }).first().click()
    await page.waitForURL((u) => !/\/login/.test(u.pathname), { timeout: 30_000 })
    return
  }
  // First run: register a throwaway staging account (same flow as the smoke test).
  acct = { email: `delivered+shots-${Date.now()}@resend.dev`, password: `Shots-${Date.now()}-pw` }
  await page.goto(`${origin}/register`)
  await page.locator('#register-first-name').fill('Design')
  await page.locator('#register-last-name').fill('Preview')
  await page.locator('#register-email').fill(acct.email)
  await page.locator('#register-password').fill(acct.password)
  await page.getByRole('button', { name: /create account/i }).click()
  await page.getByRole('button', { name: /accept terms of use/i }).click({ timeout: 30_000 })
  await page.waitForURL(/\/main/, { timeout: 30_000 })
  writeFileSync(ACCOUNT_FILE, JSON.stringify(acct, null, 2))
  console.log(`Created staging account ${acct.email} (saved in e2e/.shots-account.json)`)
}

// ---- main ----
const outDir = path.join(HERE, 'screenshots', label)
mkdirSync(outDir, { recursive: true })
const written = []
let browser
try {
  const origin = base ? base.replace(/\/+$/, '') : await startServer()
  browser = await chromium.launch()
  for (const [vpName, vp] of Object.entries(VIEWPORTS)) {
    if (only && only !== vpName) continue
    const context = await browser.newContext(vp)
    await wireNetwork(context, origin)
    const page = await context.newPage()
    page.on('pageerror', (e) => problems.push(`[${vpName}] page error: ${e.message}`))
    page.on('response', (r) => {
      if (r.status() >= 500) problems.push(`[${vpName}] HTTP ${r.status()} ${r.url()}`)
    })
    if (!noLogin) await signIn(page, origin)
    for (const p of pages) {
      const target = p.startsWith('http') ? p : `${origin}${p.startsWith('/') ? '' : '/'}${p}`
      if (PROD_HOSTS.test(target)) throw new Error(`Refusing production URL ${target}`)
      await page.goto(target, { waitUntil: 'load' })
      await settle(page)
      const slug = (p.replace(/^https?:\/\/[^/]+/, '').replace(/[^\w]+/g, '-').replace(/^-|-$/g, '') || 'root')
      const file = path.join(outDir, `${slug}-${vpName}.png`)
      await page.screenshot({ path: file, fullPage: true })
      written.push(file)
    }
    await context.close()
  }
} catch (e) {
  problems.push(`FAILED: ${e.message}`)
} finally {
  await browser?.close()
  stopServer()
}

for (const f of written) console.log(f)
if (problems.length) {
  console.log('\nProblems:\n' + problems.map((p) => '  ' + p).join('\n'))
  process.exit(problems.some((p) => /^FAILED|BLOCKED/.test(p)) ? 1 : 0)
}
