# Rep — Claude Code Guide

## Product Mission
**Purpose-driven rolodex.** Rep connects people to relevant purposes, communities, and opportunities to accelerate measurable impact (career growth, community causes, mentorship, etc.).

**North Star (Stage 2):** A new user opens Rep, says "I want to help depolarize politics in Boise," and within 60 seconds is matched to Braver Angels, introduced to 3 local bridge-builders, and invited to join a Goal Team with an AI-optimized workflow.

---

## For Collaborators

**Staging environment** (safe playground — isolated DB, can't touch prod data):
- Web: `https://rep-staging-vercel.vercel.app` — register a fresh account to test
- Backend: `https://rep-staging-backend.onrender.com`
- Staging deploys automatically from the `staging` branch

**Workflow:** branch off `Adam_July2025` → build your feature → open a PR → Adam reviews → merge to `staging` to test → Adam promotes to prod. Read `CONTRIBUTING.md` for the full workflow.

**Safe to work on freely:** anything in `web-app/` — every PR gets a Vercel preview link automatically.

**Requires Adam's review (auto-gated via CODEOWNERS):** `Python_Backend/`, DB migrations, iOS core files (`RepApp.swift`, `MainScreen.swift`), config files (`Procfile`, `requirements.txt`, `package.json`, `vercel.json`).

**Never run `flask db upgrade` on prod** — Adam only, after careful review per `DB_MIGRATION_WORKFLOW.md`.

---

## ⚠️ Critical Rules

- **Backend is LIVE production.** Auto-deploys to Render on push to `Adam_July2025`. Claude may build backend and migration changes when Adam asks for a feature, following the Backend Work Protocol below. **Every push that deploys backend code to `Adam_July2025` needs Adam's explicit approval**, after the gate and staging.
- **Never modify `RepApp.swift` or `MainScreen.swift`** without explicit instruction — these are app entry point and tab navigation.
- **DB migrations:** After pushing backend model changes, `flask db upgrade` must be run manually on the Render shell. See `DB_MIGRATION_WORKFLOW.md`. Current prod head: `a7b8c9d0e1f2`.
- **Never deploy on Friday evenings** — no weekend monitoring coverage.
- **Android shares the same backend** — `my-android-app/` is a frontend only. Never modify `Python_Backend/` for Android work.
- **S3 uploads:** always `put_object(Body=file.read())` — **never** `upload_fileobj()` (gevent monkey-patching breaks boto3's ThreadPoolExecutor).

---

## Backend Work Protocol (read before any backend or DB change)

Full guide: `my-ios-app/Python_Backend/your-app/BACKEND_GUIDE.md`. Generated inventory of all routes, tables and the migration chain: `BACKEND_MAP.md` (same folder; regenerate with `python scripts/gen_backend_map.py`).
1. **Classify the change** (guide §5): L1 code-only, L2 additive migration, L3 destructive/breaking. L3 needs Adam's decision before any code.
2. **Keep the API backward compatible** (guide §4): never remove/rename routes or response fields; new request fields optional. Shipped iOS/Android builds depend on it.
3. **Migrations:** generate against Postgres (not SQLite), set `down_revision` to the current head, `server_default` on new NOT NULL columns, a real `downgrade()`, never edit a committed migration.
4. **Run the gate** from `my-ios-app/Python_Backend/your-app`: `venv/Scripts/python.exe scripts/backend_check.py`. Throwaway local Postgres; must print `BACKEND GATE: PASS`.
5. **Independent review:** for L2/L3, run the `migration-reviewer` agent on the diff; for anything non-trivial, `backend-reviewer`.
6. **Staging first:** with Adam's OK, `git push origin HEAD:staging`. Staging's Render Pre-Deploy Command runs `flask db upgrade` automatically (prod has none, on purpose). Verify the staging deploy succeeded and the feature works.
7. **Prod:** only after Adam approves: `git push origin Adam_July2025`, then Adam runs the prod migration. Tell him the exact commands and the new head revision. Update "Current prod head" here once he confirms.
Run `/ship-backend` to walk through this.

## Claude Agent Workflow

Agents live in `.claude/agents/`; run the flows with `/ship-web` and `/ship-backend`.
- `web-builder` (builds UI in `web-app/`), `web-reviewer` (read-only diff review), `web-tester` (type-check ratchet + build + Playwright smoke tests against **staging**).
- **Web flow is fast:** `/ship-web` = scope check, one `web-reviewer` pass, then push to `staging` and `Adam_July2025`. CI (type check, build, staging smoke tests) runs on its own after the push. The guard asks Adam on **every** push to `Adam_July2025`/`master`; that prompt is his approval. Don't browser-test every small change.
- **Screenshots (optional, when asked or for big visual reworks):** `cd web-app/e2e && node shots.mjs --label before|after <routes>`, phone + desktop widths against staging data (never prod). See `web-app/e2e/README.md`.
- `backend-reviewer` and `migration-reviewer`: read-only second opinions on backend diffs and migrations. Backend code itself is written by the main session, never by a subagent.
- **Subagents can never edit the backend.** `.claude/hooks/guard-paths.mjs` denies subagent edits outside `web-app/` (and to `package.json`, `vercel.json`, `.github/`, `.claude/`, `CLAUDE.md`), and denies git commit/push, `flask`/`alembic`, `npm install` and anything pointing at the prod backend. In the main session it asks Adam only at production moments: backend pushes to `Adam_July2025`, Friday-evening or force pushes, DB commands not aimed at a local database, and edits to committed migrations, deploy config (`Procfile`, `requirements.txt`, `runtime.txt`), iOS core files or the guard itself.
- Agents never commit, push, merge or deploy. Adam approves each of: commit/push, staging fast-forward, promotion to prod.
- Backend CI: `.github/workflows/backend-ci.yml` runs the same backend gate on Python 3.12 (prod runs 3.12.9, pinned for Render by `your-app/.python-version`) + Postgres 16 on every backend push. `requirements.txt` is fully pinned to prod's versions; a weekly advisory job tests the newest library releases so upgrades are a deliberate choice.
- CI: `.github/workflows/web-ci.yml` (build + type-check ratchet; known errors in `web-app/tsc-baseline.txt`, shrink with `node scripts/tsc-baseline-check.mjs --update`). `staging-smoke.yml` runs `web-app/e2e` automatically after each successful staging deploy (and manually from the Actions tab). Staging only; creates one throwaway account per run.

---

## Architecture

| Layer | Stack |
|-------|-------|
| iOS | SwiftUI + MVVM, `@StateObject` ViewModels, `URLSession`, Kingfisher (images) |
| Web | Vue 3 + Composition API (`<script setup lang="ts">`), Tailwind CSS, Axios |
| Backend | Flask + SQLAlchemy + Alembic, hosted on Render, gunicorn + gevent (1 worker, `GeventWebSocketWorker`) |
| DB | PostgreSQL (Render) |
| Storage | S3 bucket `rep-app-dbbucket` (us-west-2) |
| Auth | JWT — `@AppStorage("jwtToken")` iOS / `localStorage` web. 401/403 → clear token, redirect login |
| Email | Resend (`RESEND_API_KEY` env var), from `contact@repsomething.com` |
| Sockets | Flask-SocketIO, `async_mode="gevent"`, `GeventWebSocketWorker` in Procfile |
| Payments | Stripe — checkout sessions + Stripe Connect for portal payouts |
| Errors | Sentry, off unless `SENTRY_DSN` (Render) / `VITE_SENTRY_DSN` (Vercel) is set. Privacy is enforced and tested: no bodies, variables, cookies, headers, query strings or console logs; member id only. Never loosen it without Adam. |

**Production URLs:**
- Backend: `https://rep-june2025.onrender.com`
- Web: `https://repsomething.com`

---

## Repo Structure

```
my-ios-app/                    ← repo root
  Python_Backend/your-app/     ← Flask backend (all backend work happens here)
    app/
      __init__.py              ← app factory, blueprint registration, CORS, limiter
      routes/
        User_Routes/           ← auth, profile, skills, payments, photos, writes
        Portal_Routes/         ← portal CRUD, sections, images, search
        Goals_Routes/          ← goal CRUD, teams, progress, invites
        Messaging_Routes/      ← DMs, group chat, reactions, edits
        public_web/            ← unauthenticated routes (public portal/goal views, contact, payments)
      models/
        People_Models/         ← User, UserType, Skill, UserSkill, messaging models
        Purpose_Models/        ← Portal, PortalGraphicSection, PortalEvent, etc.
        ValueMetric_Models/    ← Goal, GoalTeam, GoalType, ReportingIncrement, Transaction
        s3Content_Models/      ← S3Content (image metadata + ordering)
      utils/
        auth.py                ← @jwt_required decorator
        mail_utils.py          ← Resend email helper
        welcome_dm.py          ← send_welcome_dm_once(), send_founder_dm_once() (user 45 = Adam)
    migrations/versions/       ← Alembic migration files — never edit manually
    wsgi.py                    ← gunicorn entry point (gevent monkey-patches here)
    Procfile                   ← gunicorn --worker-class geventwebsocket... -w 1 wsgi:app

  web-app/src/
    pages/
      MainPages/               ← MainScreen, PortalPage, Edit_Portal, PayTransaction
      RepProfile/              ← ProfileView, EditProfile, LoginView, OnboardingView, UserPhotos, Settings
      GoalPages/               ← GoalsDetailView, EditGoal, InviteTeamSheet, Update_Goal
      Messaging/               ← Chat_Individual, Chat_Group, ChatWrapper, NewGroupChat
      CustomPortals/           ← Portal93Page (custom one-off portal)
      utils/
        api.ts                 ← axios instance with auth interceptor — always use this
        useSocketManager.ts    ← Socket.IO client manager
        socket-bridge.ts       ← event bridge between socket and Vue
    components/                ← MessageBubble, WritingToolbar, EmojiPicker, DateSeparator, etc.

  Swift FrontEnd/Rep/          ← iOS SwiftUI app
    RepApp.swift               ← ⛔ app entry point — do not touch
    MainScreen.swift           ← ⛔ tab navigation — do not touch
    APIConfig.swift            ← baseURL constant
    Components.swift           ← AuthSession, GrowingTextEditor, SafariWebView
    PortalPage.swift           ← Portal detail + PortalViewModel + all portal models
    ProfileView.swift          ← User model, ProfileViewModel, WriteBlock model
    Edit_Portal.swift          ← portal editing + image upload (off-main-thread)

  my-android-app/              ← Android frontend only (shares same backend, never modify Python_Backend for this)
```

---

## Key Patterns

### Web (Vue 3)
- **API calls:** `api.get/post/put/delete()` — always use the axios instance from `@/pages/utils/api`. Never use raw `fetch` or `axios` directly.
- **Auth:** JWT stored in `localStorage`. The `api` instance attaches `Bearer {token}` automatically. On 401/403 → clear token, redirect to `/login`.
- **Rep green:** `#8cc65d` | dark green: `#006600`
- **Modals:** `<Transition name="fade">` + `fixed inset-0 z-50` overlays
- **TypeScript:** use `ReturnType<typeof setTimeout>` not `NodeJS.Timeout`
- **Local `web-app/.env` points `VITE_API_BASE_URL` at the PRODUCTION backend.** `npm run dev` therefore reads and writes real data. For design checks use `e2e/shots.mjs` (staging), or run `VITE_API_BASE_URL=https://rep-staging-backend.onrender.com npm run dev` (logged-in calls then need `CORS_ALLOW_LOCALHOST=true` on staging, which is currently not set).
- **Tailwind 4**, loaded by `src/assets/main.css` (`@import "tailwindcss"`). `tailwind.config.js` is a leftover v3 file and is ignored. No theme tokens yet: colors are arbitrary values like `bg-[#8cc65d]`.
- **`PortalPage.vue`** uses inline `defineComponent()` + `h()` for sub-components — intentional, don't refactor to separate files
- **Image uploads:** downscale to 1600px long-edge via canvas before upload (`downscaleImageFile()` in `Edit_Portal.vue`), JPEG 0.85
- **Socket.IO client:** use `useSocketManager` composable — don't import socket directly

### iOS (SwiftUI)
- **API auth:** `Bearer {jwtToken}` header, handle 401/403 with `AuthSession.handleUnauthorized()`
- **Image upload:** multipart form-data, downscale to 1600px, JPEG 0.85 compression
- **ViewModels:** `@MainActor`, cancel `URLSessionDataTask` in `deinit`
- **Colors:** Rep green = `Color(UIColor(red: 0.549, green: 0.78, blue: 0.365, alpha: 1.0))`
- **Border:** `Color(UIColor(red: 0.894, green: 0.894, blue: 0.894, alpha: 1.0))`
- **`Int: Identifiable`** — use `@retroactive` to avoid conflicts

### Backend (Flask)
- **Auth:** `@jwt_required` decorator from `app/utils/auth.py`. Current user → `g.current_user`.
- **S3 uploads:** `put_object(Body=file.read())` — never `upload_fileobj()`.
- **Story blocks:** "delete all, recreate" strategy on save — `position` = array index.
- **Portal "Main Section":** auto-created on portal creation — filter out (`title != "Main Section"`) in gallery views.
- **Portal image order:** `S3Content.position` column (added migration `f6a7b8c9d0e1`). All S3Content reads must `ORDER BY position, id` — 4 read paths + `main_image_url` in `Portal.py`.
- **Portal create:** returns early (201) before S3 uploads; images upload in background via `socketio.start_background_task`. Kill-switch: `ASYNC_PORTAL_IMAGE_UPLOAD=false` env var.
- **Rate limiting:** Flask-Limiter on `/register` (10/hr), `/login` (5/min), portal creation (10/day).
- **CORS:** controlled by `WEB_APP_ORIGIN` env var (prod web URL) + `CORS_ALLOW_LOCALHOST=true` for local dev against staging.
- **Admin user:** user ID 45 = Adam. `users_types_id = 3` = Admin in DB checks.
- **Rep Coach (AI guide):** `app/utils/rep_coach.py` (briefing, read-only search tools, Claude loop) + `app/routes/Coach_Routes/Coach.py` (`GET /api/coach/status`, `POST /api/coach/message`). Off unless `COACH_ENABLED=true` and `ANTHROPIC_API_KEY` are set; optional `COACH_MODEL` (default `claude-sonnet-5-5`) and `COACH_DAILY_LIMIT` (default `40 per day` per member). **Saved conversations + memory:** `coach_messages` and `coach_memories` (`app/models/Coach_Models/`, migration `a7b8c9d0e1f2`), kept separate from user content and chat (the only link is `user_id`). The server owns history: `POST /api/coach/message {text}` (the old `{messages:[...]}` body still works, unsaved). Other routes: `GET/DELETE /api/coach/messages` (members can hard-delete one or all), `GET/PUT/DELETE /api/coach/memory`, and Rep Onboarding under `/api/coach/onboarding/*` (`app/utils/rep_onboarding.py`). Helpers: `app/utils/coach_store.py`. Prompt text: `app/utils/coach_prompts.py` (defaults, overridable with a prompts file via `COACH_PROMPTS_FILE`). The Anthropic client must get a plain `ssl` context — the SDK's default TLS (truststore) recurses forever under gevent.

### Payments (Stripe)
- **Checkout sessions:** `POST /api/public/create_checkout_session` → Stripe hosted page → return URL → `GET /api/public/checkout_session_status`.
- **Stripe Connect:** portals can set up Connect accounts for receiving payouts. Return URL: `/stripe-connect-return`.
- **Staging:** always use `STRIPE_SECRET_KEY=sk_test_...` on staging — never real charges.

### Real-time (Socket.IO)
- Server: `async_mode="gevent"`, worker class `GeventWebSocketWorker` (in Procfile).
- Group chat messages emit `group_message` event. Direct messages use polling fallback if WS upgrade fails (Render edge limitation — harmless).
- `REDIS_URL` env var optional — enables multi-worker message queue (not needed for single worker).

### DB Migrations
**Read `Python_Backend/your-app/DB_MIGRATION_WORKFLOW.md` before making any schema changes.** It is the full runbook and is required reading — the notes below are a quick reference only.
- **Must run from:** `my-ios-app/Python_Backend/your-app/` — wrong directory breaks everything.
- **New NOT NULL columns** must have `server_default='value'` in the migration file, not just Python `default=`. Without it, migration fails on existing rows.
- **Eventlet warnings on Render shell are harmless** — ignore `RuntimeError: Working outside of application context`. Focus on `INFO [alembic]` lines and the final revision ID.
- **Rollback:** `flask db downgrade` with **no argument** rolls back one migration (then `flask db current`). `flask db downgrade -1` fails on current Flask-Migrate.
- **Staging first:** always test migrations on staging before prod. Staging shell: Render dashboard → staging service → Shell tab.
- **Current prod head:** `a7b8c9d0e1f2`

---

## Lookup Tables (require seed data on fresh DB)

These tables must be pre-populated — a fresh staging DB needs them seeded via `flask shell`:

| Table | Rows |
|-------|------|
| `user_types` | 1=Lead, 2=Manager, 3=Designer, 4=Engineer, 5=Writer, 6=Other |
| `reporting_increments` | 1=Monthly, 2=Weekly, 3=Daily |
| `skills` | 45 entries — run `PYTHONPATH=. python app/routes/scripts/add_skills.py` |

---

## Key Files
- `Python_Backend/your-app/DB_MIGRATION_WORKFLOW.md` — **full DB migration runbook** (must-read before any schema change)
- `app/__init__.py` — Flask app factory, all blueprint registration, CORS origins, limiter init, SocketIO config
- `app/utils/auth.py` — `@jwt_required` decorator
- `app/utils/mail_utils.py` — Resend email helper
- `app/utils/welcome_dm.py` — `send_welcome_dm_once()`, `send_founder_dm_once()`
- `app/routes/Portal_Routes/Portal_Details.py` — portal create (with background S3 upload) + portal read
- `app/routes/Portal_Routes/Portal_GraphicSections.py` — image upload/reorder for portal sections
- `app/models/s3Content_Models/s3Content.py` — `S3Content` model with `position` column
- `APIConfig.swift` — iOS `baseURL` constant
- `Components.swift` — `AuthSession`, `GrowingTextEditor`, `SafariWebView`
- `web-app/src/pages/utils/api.ts` — axios instance (always use this for web API calls)

---

## Commented-Out Features (Ready to Activate)
- **Portal approval workflow** — admin approve/reject for new portals. 6 uncomments to activate (details in gitignored `PORTAL_APPROVAL_PLAN.md`).

---

## Stage 2 Roadmap (context for AI work)
1. **Intelligent Onboarding** — intent capture → interest tags → location → instant matches (Portals + People + Goal Teams). MVP: tag + location matching. Advanced: vector embeddings.
2. **AI Goal Team Workflows** — observe patterns in Goal Team chats → suggest workflow templates → automate drafts (emails, social posts, checklists). All AI actions require human approval.

---

## Gitignored Private Files
- `Python_Backend/SECURITY_PERFORMANCE_BACKLOG.md` — security/performance backlog incl. bot/spam-defense playbook
- `PORTAL_APPROVAL_PLAN.md` — approval workflow plan + activation steps
- `AI_INTEGRATION_ANALYSIS.md` — AI stack analysis and decisions
- `STAGING_SETUP.md` — staging environment setup runbook
- `TODO.md` — internal working task list
