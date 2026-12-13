from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from .conftest import API, device


def test_health(client):
    r = client.get(API + "/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_register_login_me(client, register, login):
    a = register("Alice@Example.com")
    assert a.tokens["token_type"] == "bearer"
    assert a.tokens["expires_in"] == 1800
    assert a.tokens["user"]["email"] == "alice@example.com"
    assert a.tokens["user"]["created_at"].endswith("Z")

    dup = client.post(
        API + "/auth/register", json={"email": "alice@example.com", "password": "x" * 8, "device": device()}
    )
    assert dup.status_code == 409 and dup.json()["code"] == "email_taken"

    bad = client.post(API + "/auth/login", json={"email": "alice@example.com", "password": "nope", "device": device()})
    assert bad.status_code == 401 and bad.json() == {"detail": "wrong email or password", "code": "invalid_credentials"}
    unknown = client.post(API + "/auth/login", json={"email": "x@example.com", "password": "nope", "device": device()})
    assert unknown.json()["code"] == "invalid_credentials"

    phone = login("alice@example.com", kind="mobile")
    me = phone.get("/me").json()
    assert {d["kind"] for d in me["devices"]} == {"desktop", "mobile"}
    assert me["user"]["timezone"] == "Asia/Shanghai"


def test_register_rejects_bad_timezone(client):
    r = client.post(
        API + "/auth/register",
        json={"email": "t@example.com", "password": "x" * 8, "timezone": "Mars/Base", "device": device()},
    )
    assert r.status_code == 422 and r.json()["code"] == "invalid_timezone"


def test_auth_required_and_bad_token(client):
    assert client.get(API + "/me").json()["code"] == "not_authenticated"
    r = client.get(API + "/me", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401 and r.json()["code"] == "invalid_token"


def test_refresh_rotation_and_reuse_revokes_device(client, register):
    a = register()
    old = a.tokens["refresh_token"]
    r = client.post(API + "/auth/refresh", json={"refresh_token": old})
    assert r.status_code == 200
    new = r.json()
    assert new["refresh_token"] != old and new["device_id"] == a.tokens["device_id"]
    a.tokens = new

    # Reusing the rotated token revokes the whole device, including the fresh pair.
    reuse = client.post(API + "/auth/refresh", json={"refresh_token": old})
    assert reuse.status_code == 401 and reuse.json()["code"] == "token_reused"
    assert client.post(API + "/auth/refresh", json={"refresh_token": new["refresh_token"]}).status_code == 401
    assert a.get("/me").json()["code"] == "device_revoked"


def test_refresh_expired(client, register, clock):
    a = register()
    clock.advance(days=61)
    r = client.post(API + "/auth/refresh", json={"refresh_token": a.tokens["refresh_token"]})
    assert r.status_code == 401 and r.json()["code"] == "token_expired"


def test_logout_revokes_device(client, register, login):
    a = register()
    phone = login(a.email)
    r = client.post(API + "/auth/logout", json={"refresh_token": phone.tokens["refresh_token"]})
    assert r.status_code == 204
    assert phone.get("/me").status_code == 401
    assert client.post(API + "/auth/refresh", json={"refresh_token": phone.tokens["refresh_token"]}).status_code == 401
    # Other device unaffected; revoked device hidden from /me.
    me = a.get("/me").json()
    assert [d["kind"] for d in me["devices"]] == ["desktop"]
    # Idempotent.
    assert client.post(API + "/auth/logout", json={"refresh_token": "unknown"}).status_code == 204


def test_delete_device(register, login):
    a = register()
    phone = login(a.email)
    assert a.delete(f"/devices/{phone.tokens['device_id']}").status_code == 204
    assert phone.get("/me").status_code == 401
    assert a.delete(f"/devices/{phone.tokens['device_id']}").status_code == 404


def test_link_code_qr_login(client, register, clock):
    desktop = register()
    r = desktop.post("/auth/link-codes")
    assert r.status_code == 201
    out = r.json()
    uri = urlparse(out["link_uri"])
    assert uri.scheme == "sitwell" and uri.netloc == "link"
    q = parse_qs(uri.query)
    assert q["server"] == ["http://192.168.1.10:8000"] and q["code"] == [out["code"]]
    assert "server=http%3A%2F%2F192.168.1.10%3A8000&" in out["link_uri"]

    r = client.post(API + "/auth/link", json={"code": out["code"].lower(), "device": device("mobile")})
    assert r.status_code == 200
    assert r.json()["user"]["id"] == desktop.tokens["user"]["id"]
    assert r.json()["device_id"] != desktop.tokens["device_id"]

    again = client.post(API + "/auth/link", json={"code": out["code"], "device": device("mobile")})
    assert again.status_code == 400 and again.json()["code"] == "invalid_link_code"

    expiring = desktop.post("/auth/link-codes").json()
    clock.advance(seconds=601)
    late = client.post(API + "/auth/link", json={"code": expiring["code"], "device": device("mobile")})
    assert late.json()["code"] == "invalid_link_code"


def test_login_rate_limited(client, register):
    a = register()
    codes = [
        client.post(
            API + "/auth/login", json={"email": a.email, "password": "wrong-pass", "device": device()}
        ).status_code
        for _ in range(11)
    ]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429
    r = client.post(API + "/auth/login", json={"email": a.email, "password": "wrong-pass", "device": device()})
    assert r.json()["code"] == "rate_limited" and "retry-after" in r.headers


def test_link_rate_limited(client):
    codes = [
        client.post(API + "/auth/link", json={"code": "AAAAAAAA", "device": device("mobile")}).status_code
        for _ in range(11)
    ]
    assert codes[-1] == 429 and set(codes[:10]) == {400}
