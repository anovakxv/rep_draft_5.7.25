# Rep Backend Guide

How to change the Rep backend quickly without breaking production. Read this before any backend or database work. The inventory of every route, table and migration is generated separately in [BACKEND_MAP.md](BACKEND_MAP.md) (`python scripts/gen_backend_map.py`).

All paths below are relative to `my-ios-app/Python_Backend/your-app/` unless stated.

---

## 1. What runs where

| Piece | Where | Deploys from | Notes |
|---|---|---|---|
| Prod API | Render web service, `https://rep-june2025.onrender.com` | push to `Adam_July2025` (auto) | `Procfile`: gunicorn, 1 gevent-websocket worker, `wsgi:app` |
| Staging API | Render, `https://rep-staging-backend.onrender.com` | push to `staging` (auto) | Separate database. Safe to break. |
| Prod / staging DB | Render PostgreSQL (one each) | Alembic migrations, run by hand on the Render shell | Never shared |
| Background jobs | `worker.py` with `WORKER_MODE=true` | same branch | APScheduler: `daily_email_summary` |
| Files | S3 `rep-app-dbbucket` (us-west-2) | | `put_object(Body=f.read())` only |
| Email | Resend, from `contact@repsomething.com` | | `app/utils/mail_utils.send_mail` |
| Payments | Stripe checkout + Connect, `/stripe/webhook` | | Staging uses `sk_test_` keys |
| AI | Anthropic (Rep Coach / Onboarding) | | Off unless `COACH_ENABLED=true` |

**Clients:** the web app (deploys in minutes), the iOS app and the Android app. Shipped mobile builds keep calling the API for months, so **the API must stay backward compatible** (section 4).

Python: production runs **3.12.9** (confirmed with `python --version` on the prod Render shell, 2026-12-20). `.python-version` pins it for Render; Render ignores `runtime.txt` (a Heroku convention, kept in sync only to avoid confusion), which is how prod had quietly drifted from the 3.11 that file claimed. CI tests on 3.12 (GitHub doesn't offer the exact 3.12.9 build). The local venv may be newer; that's fine for tests, but don't use 3.13+ only syntax.

## 2. Code layout and conventions

- **App factory:** `app/__init__.py` `create_app()`. It imports every model (so Alembic sees them), registers every blueprint with its URL prefix, and adds security headers. A new model module or blueprint must be added there.
- **Routes:** one blueprint per file under `app/routes/<Area>_Routes/`. Prefixes are set in `__init__.py` (`/api/user`, `/api/portal`, `/api/message`, `/api/goals`, `/api/coach`), and public routes live in `app/routes/public_web/`.
- **Models:** `app/models/<Group>/`. Tables use plural snake_case names, `users.id` foreign keys with `ondelete="CASCADE"`, and naive UTC timestamps (`datetime.utcnow`, consistent across the codebase). JSON columns use `db.JSON().with_variant(JSONB, "postgresql")`.
- **Auth:** `from app.utils.auth import jwt_required`. The decorated view gets `g.current_user`. Missing or bad token returns 401. Tokens are HS256 with `JWT_SECRET`, `{"user_id", "exp"}`, 7 days. Admin checks use user 45 (Adam) or `users_types_id == 3`; `ADMIN_USER_ID` is the sender of the welcome DM.
- **Responses:** JSON. Errors are `{"error": "message"}` with a 4xx/5xx status. Other users' data must go through the existing `as_dict()` / `manage_user_row()` helpers, which strip `email` and `username` (PII). Never return another member's email.
- **Rate limits:** Flask-Limiter, keyed on the real client IP. Register 10/hour, login 5/minute, portal create 10/day. Storage is in-memory (per process).
- **Background work:** `socketio.start_background_task(...)`. Never `upload_fileobj` or thread pools (gevent).
- **Sockets:** `app/socket_events.py` (`connect`, `join`, `join_user_room`, `join_group_chat`, ...). Group chat emits `group_message`.
- **Anthropic under gevent:** the client needs a plain `ssl` context (see `app/utils/rep_coach.py`), or TLS setup recurses forever.
- **Never touch in passing:** `Procfile`, `wsgi.py` monkey-patching order, `requirements.txt`, `runtime.txt`. Changing any of them changes how prod boots.

## 3. Environment variables

Required at boot (the app refuses to start without them): `SECRET_KEY`, `JWT_SECRET`, `PASS_SALT`, plus `DATABASE_URL` (falls back to SQLite locally).

| Area | Variables |
|---|---|
| Web / CORS | `WEB_APP_ORIGIN`, `CORS_ALLOW_LOCALHOST`, `FLASK_ENV`, `BASE_URL`, `PORT` |
| Storage | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION`, `S3_BUCKET_NAME`, `ASYNC_PORTAL_IMAGE_UPLOAD` (kill switch, default on) |
| Email / push | `RESEND_API_KEY`, `APNS_CERT_PEM` |
| Payments | `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` |
| AI | `COACH_ENABLED`, `ANTHROPIC_API_KEY`, `COACH_MODEL`, `COACH_DAILY_LIMIT`, `ONBOARDING_DAILY_LIMIT`, `COACH_PROMPTS_FILE` |
| Jobs / sockets | `WORKER_MODE`, `REDIS_URL` |
| Error tracking | `SENTRY_DSN` (off when unset), `SENTRY_ENVIRONMENT` (`production`/`staging`), `SENTRY_TRACES_SAMPLE_RATE` (default 0). Set up in `app/utils/observability.py`: no request bodies, no frame variables, no cookies; member id only. `tests/test_observability.py` proves it. Web: `VITE_SENTRY_DSN` on Vercel, `web-app/src/utils/sentrySetup.ts`. |
| Admin | `ADMIN_USER_ID` (welcome-DM sender); `ADMIN_USER_IDS` appears only in commented-out portal-approval code |

A new variable must have a safe default (the feature stays off when it's missing), and Adam adds it on Render (staging first, then prod). Never commit values.

## 4. API compatibility rules (iOS and Android depend on these)

- **Never remove or rename a route or HTTP method.** `tests/test_route_contract.py` fails if one disappears. If a route truly must go, keep it returning a harmless response until old app versions are gone, and get Adam's decision.
- **Never remove, rename or change the type of a response field.** Add new fields freely; Swift `Codable` ignores unknown keys, but a missing or retyped key breaks decoding and can crash or blank a screen.
- **New request fields must be optional,** with the old behavior when absent.
- **Keep the aliases** that exist for old clients (for example `timestamp` and `created_at` on messages).
- Auth behavior: 401/403 makes every client log the member out. Don't return those for anything except a bad or missing token or a real permission failure.

## 5. Change levels

| Level | Examples | What it needs |
|---|---|---|
| 0 | Docs, tests, scripts | The gate |
| 1 | Route logic, new endpoint, new optional field, bug fix | Gate, staging, then prod |
| 2 | **Additive** schema: new table, nullable column, column with `server_default`, new index | Level 1 + migration on staging, then on prod (Adam runs it) |
| 3 | **Destructive or breaking**: drop/rename column or table, type change, NOT NULL on existing column, data rewrite, route removal | Adam decides first. Backup. Expand-then-contract over two releases (section 7) |

## 6. The gate (run before anything leaves the machine)

```bash
cd my-ios-app/Python_Backend/your-app
python scripts/backend_check.py
```

It starts a **throwaway local Postgres** in a temp folder (never Render), then runs:
1. **Migration static checks** (`scripts/check_migrations.py`): one straight history; committed migrations untouched; new migrations have no NOT NULL without `server_default`, no unmarked destructive operations, and a real `downgrade()`.
2. **Map and contract current** (`scripts/gen_backend_map.py --check`).
3. **pytest on Postgres**: every migration applies from empty; models match the migrated schema exactly (no drift); newest migration rolls back and re-applies; whole chain down and up; register, login and `/me`; public portal list; security headers; no route removed.

GitHub runs the same gate (`.github/workflows/backend-ci.yml`) on every backend push and weekly. After adding routes, tables or migrations, run `python scripts/gen_backend_map.py` and commit the two generated files.

## 7. Writing a migration

1. Change the models.
2. Generate the migration **against Postgres, not SQLite** (SQLite autogenerate produces wrong types and spurious diffs). Start a throwaway Postgres at the current head and autogenerate there:
   ```bash
   # with a local throwaway Postgres on port 54329 (backend_check.py's helper, or initdb + pg_ctl)
   export SECRET_KEY=x JWT_SECRET=x PASS_SALT=x FLASK_APP=migrate_run.py
   export DATABASE_URL=postgresql://postgres@localhost:54329/rep_dev
   flask db upgrade            # bring the scratch DB to the current head
   flask db migrate -m "add <thing> to <table>"
   ```
   Or write it by hand from an existing file; the gate proves it matches the models either way.
3. **Edit the generated file.** Autogenerate is a draft. Check:
   - `down_revision` is the current head (BACKEND_MAP.md shows it).
   - NOT NULL new columns have `server_default` (Python `default=` doesn't apply to existing rows).
   - Explicit, stable names for indexes and constraints, matching the model.
   - `downgrade()` reverses `upgrade()` exactly.
   - Nothing unexpected (autogenerate sometimes proposes dropping something the models forgot to declare; fix the model instead).
4. Run the gate. The drift test must pass with zero differences.
5. **Never edit a committed migration.** It may already be applied on staging or prod. Write a new one.
6. One migration per feature. Keep data backfills in their own migration, in batches if the table is large.

**Expand, then contract (Level 3).** To rename or remove something safely: release 1 adds the new column/table and writes to both; release 2 (after mobile clients have moved) stops using the old one; release 3 drops it with `# destructive-ok: <reason>` and a backup.

**Deploy order and the gap.** Render deploys the new code first; the migration runs when Adam runs it. Between the two, new code runs against the old schema. So for Level 2, either (a) Adam runs `flask db upgrade` as soon as the deploy is live (a few minutes of errors only on endpoints touching the new columns), or (b) the code must tolerate the column not existing yet. A Render **pre-deploy command** (`flask db upgrade`) removes the gap entirely; it's recommended on staging (see section 10).

## 8. Release flow (staging first)

1. **Build** on `Adam_July2025` locally. Run the gate.
2. **Staging:** push the same commit to staging only:
   ```bash
   git push origin HEAD:staging
   ```
   (Works while staging has nothing that `Adam_July2025` lacks, which is the normal state.) Render deploys the staging API, and its **Pre-Deploy Command `flask db upgrade`** applies any new migration first (set 2026-12-20, staging only). A failing migration stops the staging deploy and the old version keeps running, so check the staging deploy succeeded. Then check: `curl https://rep-staging-backend.onrender.com/ping`, the staging smoke tests (they run automatically after the staging web deploy, and the web app on staging talks to the staging API), and the feature by hand.
3. **Prod:** after Adam approves, push to the prod branch:
   ```bash
   git push origin Adam_July2025
   ```
   Wait for Render to show the deploy as live, then Adam runs the same three commands on the **prod** Render shell. Check `/ping`, the logs, and the iOS app's Messages, Writes and profile screens.
4. Never on Friday evening.

## 9. Rollback

- **Code only:** `git revert <sha>` and push to `Adam_July2025` (Render redeploys), or use Render's "Rollback" to the previous deploy.
- **Migration** (on the Render shell):
  ```bash
  flask db downgrade        # rolls back ONE migration (no argument)
  flask db current          # confirm
  ```
  Do **not** type `flask db downgrade -1`: current Flask-Migrate rejects it ("No such option: -1"). `flask db downgrade <revision>` goes to a specific revision. Roll the code back as well if it needs the new schema.
- Eventlet/gevent warnings on the Render shell are noise. Read the `INFO [alembic...]` lines and the final revision.

## 10. Known gaps (backlog, ordered by risk)

1. **Library upgrades are manual (resolved Dec 2026).** `requirements.txt` pins every package, direct and transitive, to exactly what prod ran on 2026-12-20. Before that it was unpinned, and SQLAlchemy 2.1 switched plain `postgresql://` URLs to the psycopg v3 driver (not installed); `config.normalize_db_url` now pins `postgresql+psycopg2://` as well. To upgrade a library: change its pin, run the gate, ship through staging. The weekly CI job "Newest library versions (advisory)" shows whether the latest releases would pass, without blocking anything.
2. **Staging migrates itself (resolved Dec 2026).** The staging service's Render Pre-Deploy Command is `flask db upgrade`. Production deliberately has none: Adam runs prod migrations by hand after staging succeeds.
3. Rate-limit storage is in-memory (resets on deploy; per-process). A Redis store would make limits durable.
4. `migrations/env.py` uses the deprecated `get_engine()`; `datetime.utcnow()` is deprecated in Python 3.12+. Harmless today.
5. `run.py` still uses eventlet; production uses gevent via `wsgi.py`. Use `wsgi.py` semantics when in doubt.
6. Untracked leftovers `Python_Backend/app/` and `Python_Backend/migrations/` (one level up from `your-app/`) are not used. Always work inside `your-app/`.
