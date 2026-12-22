"""Socket connect must authenticate exactly as before, without printing login tokens.

Render keeps stdout as logs, so a printed JWT is a usable 7-day login for anyone who can read
them. These tests connect real Socket.IO test clients and scan everything printed.
"""
import datetime

import jwt
import pytest


def _token(user_id=4242):
    import os

    return jwt.encode(
        {"user_id": user_id, "exp": datetime.datetime.utcnow() + datetime.timedelta(minutes=5)},
        os.environ["JWT_SECRET"],
        algorithm="HS256",
    )


@pytest.fixture()
def socketio_client(app):
    from app import socketio

    def make(**kwargs):
        return socketio.test_client(app, **kwargs)

    return make


def _assert_not_printed(capsys, token):
    out = capsys.readouterr()
    printed = out.out + out.err
    # The JWT header ("eyJhbGciOi...") is identical for every token, so check the
    # parts that identify and authenticate a member: payload and signature.
    _, payload, signature = token.split(".")
    for part in (token, payload, signature):
        assert part not in printed, "a login token was printed to the logs"
    return printed


def test_ios_query_token_connects_without_printing_it(socketio_client, capsys):
    token = _token()
    client = socketio_client(query_string=f"token={token}")
    assert client.is_connected()
    received = client.get_received()
    assert any(r["name"] == "joined_user_room" and r["args"][0]["room"] == "user_4242" for r in received)
    printed = _assert_not_printed(capsys, token)
    assert "ACCEPTED" in printed and "4242" in printed  # still useful for debugging
    client.disconnect()


def test_web_auth_token_connects_without_printing_it(socketio_client, capsys):
    token = _token(77)
    client = socketio_client(auth={"token": token})
    assert client.is_connected()
    _assert_not_printed(capsys, token)
    client.disconnect()


def test_header_token_connects_without_printing_it(socketio_client, capsys):
    token = _token(78)
    client = socketio_client(headers={"Authorization": f"Bearer {token}"})
    assert client.is_connected()
    _assert_not_printed(capsys, token)
    client.disconnect()


def test_bad_token_rejected_without_printing_it(socketio_client, capsys):
    bad = _token() + "tampered"
    client = socketio_client(query_string=f"token={bad}")
    assert not client.is_connected()
    _assert_not_printed(capsys, bad)


def test_missing_token_rejected(socketio_client):
    client = socketio_client()
    assert not client.is_connected()
