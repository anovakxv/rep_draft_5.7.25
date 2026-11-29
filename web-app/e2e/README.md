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

GitHub Actions: the same suite runs automatically after every successful staging deploy, and you can also start it by hand from **Actions → Staging smoke tests → Run workflow**. A failure emails the repo owner.
