// The Sentry SDK setup, kept in its own module so errorTracking.ts can load it lazily and the
// bundler can tree-shake to just these named imports (a namespace import pulls in the whole SDK,
// including session replay and feedback widgets that Rep doesn't use).
import { init, setUser } from '@sentry/vue'
import type { App } from 'vue'
import type { Router } from 'vue-router'

function environmentFromHost(host: string): string {
  if (host === 'repsomething.com' || host.endsWith('.repsomething.com')) return 'production'
  if (host.startsWith('rep-staging-vercel')) return 'staging'
  if (host.endsWith('.vercel.app')) return 'preview'
  return 'development'
}

function stripQuery(url: unknown): unknown {
  if (typeof url !== 'string') return url
  const cut = url.search(/[?#]/)
  return cut === -1 ? url : url.slice(0, cut)
}

export function setupSentry(app: App, router: Router, dsn: string): void {
  init({
    app,
    dsn,
    environment: environmentFromHost(window.location.hostname),
    release: (import.meta.env.VITE_VERCEL_GIT_COMMIT_SHA as string | undefined) || undefined,
    tracesSampleRate: 0,
    // SDK v11 collects everything by default; switch each kind of data off explicitly.
    dataCollection: {
      userInfo: false, // we attach only the member id ourselves, below
      cookies: false,
      httpHeaders: false,
      httpBodies: [],
      urlQueryParams: false,
      stackFrameVariables: false,
      genAI: { inputs: false, outputs: false },
    },
    // Default integrations minus "Console" (console logs carry chat/socket content).
    integrations: (defaults) => defaults.filter((i) => i.name !== 'Console'),
    beforeBreadcrumb(crumb) {
      if (crumb.data) {
        for (const key of ['url', 'from', 'to']) {
          if (key in crumb.data) crumb.data[key] = stripQuery(crumb.data[key])
        }
      }
      return crumb
    },
    beforeSend(event) {
      if (event.request) {
        event.request.url = stripQuery(event.request.url) as string | undefined
        delete event.request.query_string
        delete event.request.cookies
        if (event.request.headers) delete event.request.headers.Referer
      }
      return event
    },
  })

  const memberId = localStorage.getItem('userId')
  if (memberId) setUser({ id: memberId })
  router.afterEach(() => {
    const id = localStorage.getItem('userId')
    setUser(id ? { id } : null)
  })
}
