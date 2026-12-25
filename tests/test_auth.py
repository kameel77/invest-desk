"""The gate in front of the app: closed by default, open only with a session or on this computer."""
from __future__ import annotations

import time

import pytest
from starlette.testclient import TestClient

from app import auth, config
from app.main import app

PASSWORD = "długie hasło & znaki+%"
LOCAL = ("127.0.0.1", 50000)
REMOTE = ("203.0.113.7", 50000)


def client(base="https://desk.example", address=REMOTE, **kwargs) -> TestClient:
    # No context manager: startup would begin scanning the market.
    c = TestClient(app, base_url=base, client=address, follow_redirects=False, **kwargs)
    app.middleware_stack = None      # a fresh gate, so failed attempts do not leak between tests
    return c


@pytest.fixture
def password(monkeypatch):
    monkeypatch.setattr(config, "PASSWORD", PASSWORD)


def test_every_route_is_closed_without_a_session(password):
    c = client()
    open_paths = {"/api/health", "/login"}
    checked = 0
    for route in app.routes:
        path = getattr(route, "path", "")
        if path in open_paths:
            continue
        for method in getattr(route, "methods", None) or {"GET"}:
            r = c.request(method, path.replace("{", "").replace("}", "") or "/")
            assert r.status_code == (401 if path.startswith("/api/") else 303), (method, path)
            checked += 1
    assert checked > 35
    assert c.get("/static/app.js").status_code == 303
    assert c.get("/static/styles.css").status_code == 200
    assert c.get("/api/health").json() == {"status": "ok"}


def test_login_session_and_logout(password):
    c = client()
    assert c.post("/login", data={"password": "zle"}).status_code == 401
    assert c.get("/api/account").status_code == 401
    r = c.post("/login", data={"password": PASSWORD})
    assert r.status_code == 303 and r.headers["location"] == "/"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=strict" in cookie
    assert PASSWORD not in cookie
    assert c.get("/api/account").status_code == 200
    assert c.get("/api/health").json()["login"] is True
    assert c.get("/login").headers["location"] == "/"
    assert c.post("/logout").headers["location"] == "/login"
    assert c.get("/api/account").status_code == 401


def test_cookie_is_marked_secure_behind_a_tls_proxy(password):
    c = client("http://desk.example")
    r = c.post("/login", data={"password": PASSWORD}, headers={"X-Forwarded-Proto": "https"})
    assert "secure" in r.headers["set-cookie"].lower()
    plain = client("http://desk.example").post("/login", data={"password": PASSWORD})
    assert "secure" not in plain.headers["set-cookie"].lower()
    assert "nie jest szyfrowane" in client("http://desk.example").get("/login").text
    assert "nie jest szyfrowane" not in client().get("/login").text


def test_forged_expired_and_old_password_sessions_are_refused(password, monkeypatch):
    c = client()
    c.post("/login", data={"password": PASSWORD})
    good = c.cookies[auth.COOKIE]
    expires, signature = good.split(".")

    def status(cookie: str) -> int:
        return client().get("/api/account", headers={"Cookie": f"{auth.COOKIE}={cookie}"}).status_code

    assert status(good) == 200
    for bad in ("", ".", "abc", f"{int(expires) + 1}.{signature}", f"{expires}.", f"{expires}.{'0' * 64}", "9" * 5000 + ".x"):
        assert status(bad) == 401, bad[:40]
    with monkeypatch.context() as m:
        m.setattr(auth.time, "time", lambda now=time.time(): now + auth.SESSION_SECONDS + 5)
        assert status(good) == 401
    monkeypatch.setattr(config, "PASSWORD", "zupełnie inne hasło")
    assert status(good) == 401


def test_guessing_is_limited_but_sessions_keep_working(password):
    c, guest = client(), None
    c.post("/login", data={"password": PASSWORD})
    guest = TestClient(app, base_url="https://desk.example", client=REMOTE, follow_redirects=False)
    codes = [guest.post("/login", data={"password": f"proba {i}"}).status_code for i in range(auth.MAX_FAILURES + 1)]
    assert codes == [401] * auth.MAX_FAILURES + [429]
    assert guest.post("/login", data={"password": PASSWORD}).status_code == 429
    assert c.get("/api/account").status_code == 200
    assert client().post("/login", content=b"password=" + b"a" * 5000).status_code == 413


def test_without_a_password_only_this_computer_gets_in():
    assert client("http://127.0.0.1:8770", LOCAL).get("/api/account").status_code == 200
    assert client("http://localhost:8770", LOCAL).get("/").status_code == 200
    closed = [
        client("http://desk.example", REMOTE),                      # another device
        client("http://localhost:8770", REMOTE),                    # forged Host header
        client("http://desk.example", LOCAL),                       # proxy on this computer, or DNS rebinding
        client("http://localhost:8770", LOCAL, headers={"X-Forwarded-For": "203.0.113.7"}),
    ]
    for c in closed:
        assert c.get("/api/account").status_code == 503
        page = c.get("/")
        assert page.status_code == 503 and "TD_PASSWORD" in page.text
        assert c.post("/login", data={"password": ""}).status_code == 503
        assert c.get("/api/health").json() == {"status": "ok"}


def test_short_password_keeps_the_app_closed(monkeypatch):
    monkeypatch.setattr(config, "PASSWORD", "krotkie")
    for c in (client(), client("http://localhost:8770", LOCAL)):
        assert c.get("/").status_code == 503
        assert c.post("/login", data={"password": "krotkie"}).status_code == 503


def test_other_websites_cannot_change_data():
    c = client("http://127.0.0.1:8770", LOCAL)
    assert c.post("/api/account/reset", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert c.post("/api/account/reset", headers={"Sec-Fetch-Site": "same-origin"}).status_code == 200


def test_session_key_is_private(password, tmp_path):
    client().post("/login", data={"password": PASSWORD})
    key = tmp_path / "session.key"
    assert key.stat().st_size == 32 and key.stat().st_mode & 0o077 == 0
