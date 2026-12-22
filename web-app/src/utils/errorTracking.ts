// Error tracking (Sentry) for the web app.
//
// Off unless VITE_SENTRY_DSN is set at build time (Vercel env var). Without it the bundler drops
// the SDK entirely; with it, the SDK loads in a separate chunk after the app starts.
//
// Privacy, matching the backend (app/utils/observability.py), configured in sentrySetup.ts:
//  - no console breadcrumbs (the app logs chat/socket activity to the console),
//  - query strings stripped from every URL (reset-password links carry tokens),
//  - no cookies, headers, bodies or variable values; only the member's numeric id is attached,
//  - errors only: no performance tracing, no session replay.
import type { App } from 'vue'
import type { Router } from 'vue-router'

export function initErrorTracking(app: App, router: Router): void {
  const dsn = import.meta.env.VITE_SENTRY_DSN as string | undefined
  if (!dsn) return
  import('./sentrySetup')
    .then(({ setupSentry }) => setupSentry(app, router, dsn))
    .catch(() => {
      // Never let error tracking break the app.
    })
}
