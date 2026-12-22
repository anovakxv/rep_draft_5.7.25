# Rep web smoke tests (staging only)

Browser tests that exercise the real web app against the **staging** site, so a broken sign-up or a crashing page is caught before promoting to prod.

- Runs against `https://rep-staging-vercel.vercel.app` (override with `STAGING_URL`). The config refuses to run against `repsomething.com`.
- The sign-up test creates one fresh account on the isolated staging DB per run, using a `@resend.dev` test address so no real email bounces.
- Independent of the app: own `package.json`, nothing here ships to users.

```bash
cd web-app/e2e
npm install
npx playwright install chromium   # one time
npm test
```

Add a test by copying one in `tests/smoke.spec.ts`. Keep them short and focused on "can a person still do the main thing".

## Screenshots for design changes

`shots.mjs` takes full-page screenshots at phone (390px) and desktop (1440px) widths, so a visual change can be looked at before it ships:

```bash
cd web-app/e2e
node shots.mjs --label before /main /login     # before editing
node shots.mjs --label after  /main /login     # after
```

- Starts its own Vite dev server with the API pointed at **staging** (your `web-app/.env` points at production; this overrides it), and relays API calls through Playwright, so staging's CORS settings don't matter.
- Any request to the production backend is blocked and fails the run; `--base` refuses repsomething.com.
- Signs in with a throwaway staging account, created on first run and saved in `e2e/.shots-account.json` (gitignored). Or set `SHOTS_EMAIL` / `SHOTS_PASSWORD`.
- Options: `--no-login`, `--only mobile|desktop`, `--base https://rep-staging-vercel.vercel.app` (shoot the deployed staging site, e.g. for a "before" set).
- Output: `e2e/screenshots/<label>/<route>-<mobile|desktop>.png` (gitignored).

GitHub Actions: the same suite runs automatically after every successful staging deploy, and you can also start it by hand from **Actions → Staging smoke tests → Run workflow**. A failure emails the repo owner.
