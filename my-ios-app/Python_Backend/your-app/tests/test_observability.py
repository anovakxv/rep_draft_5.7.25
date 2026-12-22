"""Error tracking (Sentry): off by default, and private when on.

Nothing here talks to Sentry: events are captured by an in-memory transport.
"""
import json
import uuid

import pytest
import sentry_sdk
from flask import Flask, request
from sentry_sdk.transport import Transport

from app.utils import observability


class CaptureTransport(Transport):
    def __init__(self, options=None):
        super().__init__(options)
        self.events = []

    def capture_envelope(self, envelope):
        event = envelope.get_event()
        if event is not None:
            self.events.append(event)


@pytest.fixture()
def sentry_on(monkeypatch):
    """Run init_sentry() for real with a fake DSN, routing events to memory."""
    transport = CaptureTransport()
    real_init = sentry_sdk.init

    def init_with_capture(*args, **kwargs):
        kwargs["transport"] = transport
        return real_init(*args, **kwargs)

    monkeypatch.setattr(sentry_sdk, "init", init_with_capture)
    monkeypatch.setenv("SENTRY_DSN", "https://public@example.invalid/1")
    monkeypatch.setenv("SENTRY_ENVIRONMENT", "test")
    monkeypatch.setattr(observability, "_enabled", False)
    assert observability.init_sentry() is True
    yield transport
    sentry_sdk.get_client().close()
    real_init(dsn=None)  # back to a disabled client for the rest of the test session
    observability._enabled = False


def test_off_without_dsn(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.setattr(observability, "_enabled", False)
    assert observability.init_sentry() is False
    observability.set_member(123)  # must be a harmless no-op


def test_error_reported_without_member_content(sentry_on):
    mini = Flask("sentry_probe")

    @mini.route("/boom", methods=["POST"])
    def boom():
        # Like Rep's real routes: request data sits in a local variable when something fails.
        data = request.get_json()
        auth = request.headers.get("Authorization")
        observability.set_member(42)
        raise RuntimeError(f"probe failure ({len(data)} fields, auth={bool(auth)})")

    # Built at run time: Sentry includes a few lines of SOURCE around the failing line, so a
    # literal here would show up as code context and hide whether real data leaked.
    tag = uuid.uuid4().hex
    secret, password, token, cookie = (f"{kind}-{tag}" for kind in ("message", "pw", "token", "cookie"))
    resp = mini.test_client().post(
        "/boom",
        json={"text": secret, "password": password},
        headers={"Authorization": f"Bearer {token}", "Cookie": f"session={cookie}"},
    )
    assert resp.status_code == 500
    sentry_sdk.get_client().flush()

    assert sentry_on.events, "the error was not reported"
    event = sentry_on.events[-1]
    dumped = json.dumps(event, default=str)
    assert "probe failure" in dumped
    assert event.get("environment") == "test"
    assert event.get("user", {}).get("id") == "42"
    # privacy: no request body, no token, no cookie, no password
    for leaked in (secret, password, token, cookie):
        assert leaked not in dumped, f"{leaked!r} leaked into the Sentry event"


def test_query_string_tokens_not_reported(sentry_on):
    """iOS sends its JWT as /socket.io/?token=...; verify_email links carry tokens too."""
    mini = Flask("sentry_probe_qs")

    @mini.route("/verify_email")
    def verify():
        raise RuntimeError("probe failure in verify")

    tag = uuid.uuid4().hex
    resp = mini.test_client().get(f"/verify_email?token=qs-{tag}&keyword=search-{tag}")
    assert resp.status_code == 500
    sentry_sdk.get_client().flush()

    assert sentry_on.events, "the error was not reported"
    dumped = json.dumps(sentry_on.events[-1], default=str)
    assert "probe failure in verify" in dumped
    assert tag not in dumped, "a query-string token or search text leaked into the Sentry event"


def test_database_error_values_not_reported(sentry_on):
    """SQLAlchemy errors embed the values being written ('[parameters: ...]')."""
    from sqlalchemy.exc import IntegrityError

    mini = Flask("sentry_probe_db")
    tag = uuid.uuid4().hex
    secret_text, secret_email = f"dbmsg-{tag}", f"member-{tag}@example.test"

    @mini.route("/save", methods=["POST"])
    def save():
        raise IntegrityError(
            "INSERT INTO direct_messages (text, email) VALUES (%(text)s, %(email)s)",
            {"text": secret_text, "email": secret_email},
            # Postgres adds a DETAIL line that repeats the offending value.
            Exception(
                'duplicate key value violates unique constraint "users_email_key"\n'
                f"DETAIL:  Key (email)=({secret_email}) already exists."
            ),
        )

    resp = mini.test_client().post("/save")
    assert resp.status_code == 500
    sentry_sdk.get_client().flush()

    assert sentry_on.events, "the error was not reported"
    dumped = json.dumps(sentry_on.events[-1], default=str)
    assert "IntegrityError" in dumped
    assert "duplicate key value" in dumped  # the useful part of the message survives
    for leaked in (secret_text, secret_email):
        assert leaked not in dumped, f"{leaked!r} leaked into the Sentry event"
