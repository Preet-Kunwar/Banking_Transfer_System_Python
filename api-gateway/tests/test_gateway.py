from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import jwt
from starlette.datastructures import Headers, URL

from app.config import settings
from app.main import app, gateway_proxy


def make_token(jti="jti-1", sub="aarav", role="USER", account_number="123456789012", exp_delta_seconds=3600):
    now = datetime.now(timezone.utc)
    payload = {
        "jti": jti,
        "sub": sub,
        "userId": "u-1",
        "role": role,
        "accountNumber": account_number,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=exp_delta_seconds)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def run_coro(coro):
    """Step an async coroutine without creating a Windows ProactorEventLoop socketpair."""
    try:
        coro.send(None)
    except StopIteration as stop:
        return stop.value
    raise AssertionError("Coroutine yielded unexpectedly")


def call_gateway(method, path, *, headers=None, query="", body=b"", blacklisted=0, mock_request=None):
    app.state.redis = SimpleNamespace(
        incr=AsyncMock(return_value=1),
        expire=AsyncMock(),
        exists=AsyncMock(return_value=blacklisted),
    )
    app.state.http = SimpleNamespace(
        request=mock_request or AsyncMock(return_value=httpx.Response(200, json={"ok": True}))
    )

    async def _body():
        return body

    fake_request = SimpleNamespace(
        method=method,
        url=URL(f"http://testserver{path}" + (f"?{query}" if query else "")),
        headers=Headers(headers or {}),
        client=SimpleNamespace(host="127.0.0.1"),
        body=_body,
    )
    return run_coro(gateway_proxy(fake_request, path.removeprefix("/api/v1/")))


def test_public_route_strips_spoofed_headers():
    captured_headers = {}

    async def mock_request(method, url, headers=None, content=None):
        captured_headers.update(headers or {})
        return httpx.Response(200, json={"ok": True})

    resp = call_gateway(
        "POST",
        "/api/v1/auth/login",
        headers={"X-User-Role": "ADMIN", "X-Internal-Secret": "spoof"},
        body=b'{"username":"aarav","password":"Password123!"}',
        mock_request=mock_request,
    )
    assert resp.status_code == 200
    assert "x-user-role" not in {k.lower() for k in captured_headers}
    assert "x-internal-secret" not in {k.lower() for k in captured_headers}


def test_protected_route_without_token_returns_401():
    resp = call_gateway("GET", "/api/v1/accounts/me")
    assert resp.status_code == 401
    assert b"Authentication is required" in resp.body


def test_expired_jwt_returns_401():
    token = make_token(exp_delta_seconds=-60)
    resp = call_gateway("GET", "/api/v1/accounts/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert b"expired" in resp.body.lower()


def test_blacklisted_jwt_returns_401():
    token = make_token(jti="jti-logged-out")
    resp = call_gateway(
        "GET",
        "/api/v1/accounts/me",
        headers={"Authorization": f"Bearer {token}"},
        blacklisted=1,
    )
    assert resp.status_code == 401


def test_user_token_on_admin_route_returns_403():
    token = make_token(role="USER")
    resp = call_gateway("GET", "/api/v1/admin/users", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


def test_valid_token_injects_trusted_headers():
    token = make_token(role="USER", account_number="123456789012")
    captured_headers = {}

    async def mock_request(method, url, headers=None, content=None):
        captured_headers.update(headers or {})
        return httpx.Response(200, json={"accountNumber": "123456789012"})

    resp = call_gateway(
        "GET",
        "/api/v1/accounts/me",
        headers={"Authorization": f"Bearer {token}", "X-User-Role": "ADMIN"},
        mock_request=mock_request,
    )
    assert resp.status_code == 200
    assert captured_headers["X-Internal-Secret"] == settings.internal_gateway_secret
    assert captured_headers["X-User-Role"] == "USER"
    assert captured_headers["X-Account-Number"] == "123456789012"
