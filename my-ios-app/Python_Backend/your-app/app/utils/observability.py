# Rep
# Copyright (c) 2026 Networked Capital Inc. All rights reserved.
#
# Error tracking (Sentry). Off unless SENTRY_DSN is set, so local runs, tests and any
# environment without the variable behave exactly as before.
#
#   SENTRY_DSN                  the backend project's DSN (Render: prod + staging)
#   SENTRY_ENVIRONMENT          "production" / "staging" (default: production, so staging MUST set it)
#   SENTRY_TRACES_SAMPLE_RATE   performance tracing, 0..1 (default 0: errors only, saves quota)
#
# Privacy: no request bodies and no frame variables (members' messages and Coach chats never
# leave the server), no cookies, no IPs; only the member's numeric id is attached to an error.
# tests/test_observability.py proves this with a real captured event.

import logging
import os
import re

logger = logging.getLogger(__name__)

_enabled = False

# SQLAlchemy error text embeds the bound values ("[parameters: {...}]") and Postgres adds
# "DETAIL:  Key (email)=(...) already exists." Both can hold member data.
_SQL_PARAMS = re.compile(r"\[parameters:.*?(?=\n\(Background on this error|\Z)", re.DOTALL)
_PG_DETAIL = re.compile(r"DETAIL:[^\n]*")


def _scrub_text(text):
    if not isinstance(text, str):
        return text
    text = _SQL_PARAMS.sub("[parameters: <removed>]", text)
    return _PG_DETAIL.sub("DETAIL: <removed>", text)


def _strip_query(url):
    if not isinstance(url, str):
        return url
    for sep in ("?", "#"):
        url = url.split(sep, 1)[0]
    return url


def _before_send(event, hint):
    """Last line of privacy defense: runs on every event before it leaves the server."""
    request = event.get("request")
    if isinstance(request, dict):
        # Query strings carry tokens (iOS sends its JWT as /socket.io/?token=..., and
        # verify_email links) and members' search text.
        request.pop("query_string", None)
        request["url"] = _strip_query(request.get("url"))
        request.pop("cookies", None)
        request.pop("data", None)
    for exc in (event.get("exception") or {}).get("values") or []:
        if isinstance(exc, dict):
            exc["value"] = _scrub_text(exc.get("value"))
    logentry = event.get("logentry")
    if isinstance(logentry, dict):
        for key in ("message", "formatted"):
            logentry[key] = _scrub_text(logentry.get(key))
        logentry.pop("params", None)
    if "message" in event:
        event["message"] = _scrub_text(event.get("message"))
    for crumb in (event.get("breadcrumbs") or {}).get("values") or []:
        _before_breadcrumb(crumb, None)
    return event


def _before_breadcrumb(crumb, hint):
    if not isinstance(crumb, dict):
        return crumb
    crumb["message"] = _scrub_text(crumb.get("message"))
    data = crumb.get("data")
    if isinstance(data, dict):
        for key in ("url", "from", "to"):
            if key in data:
                data[key] = _strip_query(data[key])
        data.pop("http.query", None)
        data.pop("http.fragment", None)
    return crumb


def init_sentry():
    """Initialize Sentry once. Safe to call repeatedly. Returns True if active."""
    global _enabled
    if _enabled:
        return True
    dsn = os.getenv("SENTRY_DSN", "").strip()
    if not dsn:
        return False
    try:
        import sentry_sdk
        from sentry_sdk.integrations.flask import FlaskIntegration

        # None (not 0) when unset: tracing fully off, so no sentry-trace/baggage headers get
        # added to outgoing calls to Stripe, Resend, Anthropic or S3.
        traces = None
        raw = os.getenv("SENTRY_TRACES_SAMPLE_RATE", "").strip()
        if raw:
            try:
                traces = float(raw)
            except ValueError:
                traces = None
        sentry_sdk.init(
            dsn=dsn,
            environment=os.getenv("SENTRY_ENVIRONMENT", "production"),
            release=os.getenv("RENDER_GIT_COMMIT") or None,  # Render sets this to the deployed commit
            integrations=[FlaskIntegration()],
            send_default_pii=False,
            max_request_body_size="never",
            # Frame locals hold request data (e.g. `data = request.get_json()` with a member's
            # message or password). Stack traces keep file and line; values are left out.
            include_local_variables=False,
            traces_sample_rate=traces,
            trace_propagation_targets=[],
            before_send=_before_send,
            before_breadcrumb=_before_breadcrumb,
        )
        _enabled = True
        logger.info("Sentry error tracking enabled")
    except Exception:  # never let monitoring stop the app from starting
        logger.exception("Sentry init failed; continuing without error tracking")
    return _enabled


def set_member(user_id):
    """Tag errors in this request with the member's id (no email or name)."""
    if not _enabled:
        return
    try:
        import sentry_sdk

        sentry_sdk.set_user({"id": str(user_id)})
    except Exception:
        pass
