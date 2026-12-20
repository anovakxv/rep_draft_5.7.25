"""Test setup for the Rep backend.

Two tiers:
  * No database needed: app boot + API route contract. Always runs (in-memory SQLite).
  * Postgres tests (migrations, auth flow): run when TEST_DATABASE_URL points at a Postgres
    server you can create databases on, e.g. postgresql://postgres@localhost:54329/postgres.
    A fresh, uniquely named database is created for the session and dropped afterwards, so
    the tests never touch an existing database. scripts/backend_check.py starts a throwaway
    local Postgres for you; CI uses a Postgres service container.

Never point TEST_DATABASE_URL at Render. The guard below refuses non-local hosts.
"""
import os
import sys
import uuid

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
APP_ROOT = os.path.dirname(HERE)  # .../Python_Backend/your-app
if APP_ROOT not in sys.path:
    sys.path.insert(0, APP_ROOT)

TEST_DB = os.environ.get("TEST_DATABASE_URL", "").strip()
_created_db = {"url": None, "name": None, "admin": None}


def _refuse_remote(url):
    from sqlalchemy.engine import make_url

    host = (make_url(url).host or "").lower()
    if host not in ("localhost", "127.0.0.1", "postgres", "::1"):
        raise RuntimeError(
            f"TEST_DATABASE_URL host '{host}' is not local. Tests create and drop databases; "
            "they must never run against Render or any shared server."
        )


def pytest_configure(config):
    config.addinivalue_line("markers", "pg: needs TEST_DATABASE_URL (Postgres)")
    # Config reads env at import time, so everything is set before the app is imported.
    os.environ.setdefault("SECRET_KEY", "test-secret")
    os.environ.setdefault("JWT_SECRET", "test-jwt-secret")
    os.environ.setdefault("PASS_SALT", "test-salt")
    os.environ.pop("COACH_ENABLED", None)
    os.environ.pop("WORKER_MODE", None)
    os.environ.pop("REDIS_URL", None)

    if not TEST_DB:
        os.environ["DATABASE_URL"] = "sqlite://"
        return

    _refuse_remote(TEST_DB)
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    # Same driver pinning as config.normalize_db_url. (Importing config here would freeze its
    # DATABASE_URL before the test database exists, so it's inlined.)
    raw = TEST_DB
    for prefix in ("postgres://", "postgresql://"):
        if raw.startswith(prefix):
            raw = "postgresql+psycopg2://" + raw[len(prefix):]
    base = make_url(raw)
    name = f"rep_test_{uuid.uuid4().hex[:10]}"
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    url = base.set(database=name).render_as_string(hide_password=False)
    _created_db.update(url=url, name=name, admin=admin)
    os.environ["DATABASE_URL"] = url


def pytest_unconfigure(config):
    if _created_db["admin"] is not None:
        from sqlalchemy import text

        with _created_db["admin"].connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{_created_db["name"]}" WITH (FORCE)'))
        _created_db["admin"].dispose()


def pytest_collection_modifyitems(config, items):
    if TEST_DB:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL not set (Postgres tests run in CI and scripts/backend_check.py)")
    for item in items:
        if "pg" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def app():
    from app import create_app

    application = create_app()
    application.config.update(TESTING=True, RATELIMIT_ENABLED=False)
    try:
        from app import limiter

        limiter.enabled = False
    except Exception:
        pass
    if TEST_DB:
        import flask_migrate

        with application.app_context():
            flask_migrate.upgrade(directory=os.path.join(APP_ROOT, "migrations"))
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture(scope="session")
def migrations_dir():
    return os.path.join(APP_ROOT, "migrations")
