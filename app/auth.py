"""Password login for a copy of the app that is reachable over a network.

One user, one password (TD_PASSWORD). Everything is closed by default: only the
login page, its stylesheet and fonts, and a bare health check answer without a
session. Without a password the app serves the computer it runs on and nobody else,
so a deployment that forgot to set one stays shut instead of open.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from collections import deque
from html import escape
from typing import Any
from urllib.parse import parse_qs

from starlette.datastructures import Headers
from starlette.requests import HTTPConnection
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from . import config

COOKIE = "td_session"
SESSION_SECONDS = 30 * 86_400
MIN_LENGTH = 12
# Wrong passwords accepted per minute, counted together for every client: behind a
# reverse proxy all of them share one address, and forwarded addresses can be forged.
MAX_FAILURES, FAILURE_WINDOW = 10, 60
MAX_FORM_BYTES = 4096
LOOPBACK = {"127.0.0.1", "::1"}
LOCAL_NAMES = {"127.0.0.1", "[::1]", "localhost"}
FORWARDED = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip")


def _secret() -> bytes:
    """Random key kept next to the database, so a session cookie says nothing about the password."""
    path = config.DATA_DIR / "session.key"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        key = path.read_bytes()
        if len(key) < 32:
            raise RuntimeError(f"{path} is damaged; delete it and start again")
        return key
    with os.fdopen(fd, "wb") as f:
        key = secrets.token_bytes(32)
        f.write(key)
    return key


def is_local(scope: dict[str, Any], headers: Headers) -> bool:
    """A request made on this computer itself, not passed on by a proxy running on it."""
    host = headers.get("host", "").lower()
    name = host.rsplit(":", 1)[0] if not host.endswith("]") else host
    client = (scope.get("client") or ("",))[0]
    return client in LOOPBACK and name in LOCAL_NAMES and not any(h in headers for h in FORWARDED)


def _is_https(scope: dict[str, Any], headers: Headers) -> bool:
    return scope.get("scheme") == "https" or headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"


def _page(title: str, body: str, status: int) -> HTMLResponse:
    return HTMLResponse(f"""<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark"><meta name="robots" content="noindex">
<title>{title} · Trading Desk</title>
<script>try {{ if (localStorage.getItem("tdTheme") === "light") document.documentElement.dataset.theme = "light"; }} catch (e) {{ /* storage blocked */ }}</script>
<link rel="stylesheet" href="/static/styles.css?v=20261225-10"></head>
<body class="login"><main class="card">
<p class="brand"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20V10M10 20V4M16 20v-8M22 20V7"/></svg>Trading Desk</p>
<h1>{title}</h1>
{body}
</main></body></html>""", status, headers={"Cache-Control": "no-store"})


def _login_page(encrypted: bool, error: str = "", status: int = 200) -> HTMLResponse:
    warning = "" if encrypted else (
        '<p class="callout warn">To połączenie nie jest szyfrowane. Hasło może podejrzeć ktoś w tej samej '
        "sieci lub po drodze do serwera. Włącz HTTPS.</p>")
    problem = f'<p class="neg" id="loginError" role="alert">{escape(error)}</p>' if error else ""
    described = ' aria-invalid="true" aria-describedby="loginError"' if error else ""
    return _page("Zaloguj się", f"""{warning}<form method="post" action="/login">
<label for="password">Hasło</label>
<input id="password" name="password" type="password" autocomplete="current-password" required autofocus{described}>
{problem}<button class="btn">Zaloguj się</button></form>""", status)


def _setup_page() -> HTMLResponse:
    return _page("Aplikacja jest zamknięta", f"""<p>Pod adresem sieciowym działa tylko z hasłem. Ustaw na serwerze zmienną
<code>TD_PASSWORD</code> (co najmniej {MIN_LENGTH} znaków) i uruchom aplikację ponownie.</p>""", 503)


class PasswordGate:
    """ASGI middleware in front of the whole app."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self._key: tuple[str, bytes] | None = None
        self._failures: deque[float] = deque()

    # --- session --------------------------------------------------------------

    def _sign(self, expires: str) -> str:
        if self._key is None or self._key[0] != config.PASSWORD:
            # The password is part of the key: changing it signs everyone out.
            self._key = (config.PASSWORD, hmac.new(_secret(), config.PASSWORD.encode(), hashlib.sha256).digest())
        return hmac.new(self._key[1], expires.encode(), hashlib.sha256).hexdigest()

    def _signed_in(self, cookie: str | None) -> bool:
        expires, _, signature = (cookie or "").partition(".")
        if not (expires.isascii() and expires.isdigit() and len(expires) <= 12 and signature.isascii()):
            return False
        return hmac.compare_digest(signature, self._sign(expires)) and int(expires) > time.time()

    # --- requests -------------------------------------------------------------

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":            # the app has no websockets
            await send({"type": "websocket.close", "code": 1008})
            return
        response = await self._answer(scope, receive)
        await (response or self.app)(scope, receive, send)

    async def _answer(self, scope: dict[str, Any], receive: Any) -> Response | None:
        """The gate's own response, or None to let the request through."""
        conn = HTTPConnection(scope)
        path, method, headers = scope["path"], scope["method"], conn.headers
        # Another website must not be able to change data through the browser, with or without a password.
        if method not in ("GET", "HEAD", "OPTIONS") and headers.get("sec-fetch-site", "none") not in ("same-origin", "none"):
            return JSONResponse({"detail": "żądanie z innej strony"}, 403)
        if path == "/static/styles.css" or path.startswith("/static/fonts/"):
            return None

        if not config.PASSWORD and is_local(scope, headers):
            return RedirectResponse("/", 303) if path in ("/login", "/logout") else None
        ready = len(config.PASSWORD) >= MIN_LENGTH
        signed_in = ready and self._signed_in(conn.cookies.get(COOKIE))
        if path == "/api/health" and not signed_in:
            return JSONResponse({"status": "ok"})
        if not ready:
            return JSONResponse({"detail": "ustaw TD_PASSWORD"}, 503) if path.startswith("/api/") else _setup_page()
        encrypted = _is_https(scope, headers)
        if path == "/login":
            if method == "POST":
                return await self._login(receive, encrypted)
            return RedirectResponse("/", 303) if signed_in else _login_page(encrypted)
        if signed_in:
            if path == "/logout" and method == "POST":
                response = RedirectResponse("/login", 303)
                response.delete_cookie(COOKIE, httponly=True, samesite="strict", secure=encrypted)
                return response
            return None
        if path.startswith("/api/"):
            return JSONResponse({"detail": "zaloguj się"}, 401)
        return RedirectResponse("/login", 303)

    async def _login(self, receive: Any, encrypted: bool) -> Response:
        now = time.monotonic()
        while self._failures and now - self._failures[0] > FAILURE_WINDOW:
            self._failures.popleft()
        if len(self._failures) >= MAX_FAILURES:
            response = _login_page(encrypted, "Za dużo błędnych prób. Spróbuj ponownie za minutę.", 429)
            response.headers["Retry-After"] = str(FAILURE_WINDOW)
            return response
        body = b""
        while True:
            message = await receive()
            body += message.get("body", b"")
            if len(body) > MAX_FORM_BYTES:
                return _login_page(encrypted, "Hasło jest za długie.", 413)
            if message["type"] == "http.disconnect" or not message.get("more_body"):
                break
        given = parse_qs(body, keep_blank_values=True).get(b"password", [b""])[0]
        if not hmac.compare_digest(given, config.PASSWORD.encode()):
            self._failures.append(now)
            return _login_page(encrypted, "Nieprawidłowe hasło.", 401)
        expires = str(int(time.time()) + SESSION_SECONDS)
        response = RedirectResponse("/", 303)
        response.set_cookie(COOKIE, f"{expires}.{self._sign(expires)}", max_age=SESSION_SECONDS,
                            httponly=True, samesite="strict", secure=encrypted)
        return response
