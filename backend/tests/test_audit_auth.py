"""Audit P0-6 / P0-7: registration hardening, login throttling, rate-limit identity."""
import pytest


def _reg(client, **kw):
    body = {"email": "new@example.com", "password": "a-long-passw0rd", "name": "New"}
    body.update(kw)
    return client.post("/api/v1/auth/register", json=body)


def test_registration_disabled_by_default(client):
    assert _reg(client).status_code == 403


@pytest.fixture
def reg_on(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "ALLOW_SELF_REGISTRATION", True)


def test_password_policy_and_blank_name(client, reg_on):
    assert _reg(client, password="a").status_code == 422
    assert _reg(client, password="").status_code == 422
    assert _reg(client, name="").status_code == 422
    assert _reg(client, name="   ").status_code == 422
    assert _reg(client, password="aaaaaaaaaaaa").status_code == 422


def test_email_case_insensitive_and_domain_allowlist(client, reg_on, monkeypatch):
    assert _reg(client, email="Mixed@Example.com").status_code == 200
    assert _reg(client, email="mixed@example.com").status_code == 400
    r = client.post("/api/v1/auth/login", json={"email": "MIXED@example.com", "password": "a-long-passw0rd"})
    assert r.status_code == 200
    from app.config import settings
    monkeypatch.setattr(settings, "SELF_REGISTRATION_ALLOWED_DOMAINS", "corp.com")
    assert _reg(client, email="x@example.com").status_code == 403
    assert _reg(client, email="x@corp.com").status_code == 200


def test_duplicate_employee_id_is_409_not_500(client, reg_on):
    assert _reg(client, employee_id="EMP1").status_code == 200
    assert _reg(client, email="b@example.com", employee_id="EMP1").status_code == 409


def test_login_lockout_after_repeated_failures(client, test_user):
    for _ in range(8):
        assert client.post("/api/v1/auth/login", json={"email": "test@example.com", "password": "bad"}).status_code == 401
    # locked: even the right password is refused
    r = client.post("/api/v1/auth/login", json={"email": "test@example.com", "password": "testpass123"})
    assert r.status_code == 429


def test_rate_limit_keyed_by_user_not_shared_ip(client, test_user, hr_user, auth_headers, hr_auth_headers):
    from app.middleware.rate_limit import get_rate_limiter
    lim = get_rate_limiter()
    hits = 0
    for _ in range(60):
        r = client.get("/api/v1/auth/me", headers=auth_headers)
        if r.status_code == 429:
            break
        hits += 1
    assert r.status_code == 429  # first user exhausted their own bucket
    # a different authenticated user on the same IP is unaffected
    assert client.get("/api/v1/auth/me", headers=hr_auth_headers).status_code == 200


def test_forwarded_for_only_trusted_from_proxy(monkeypatch):
    from starlette.requests import Request
    from app.config import settings
    from app.core.client_identity import client_ip

    def mk(peer, xff):
        scope = {"type": "http", "headers": [(b"x-forwarded-for", xff.encode())], "client": (peer, 1234)}
        return Request(scope)

    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", "")
    assert client_ip(mk("10.0.0.1", "1.2.3.4")) == "10.0.0.1"
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", "10.0.0.0/8")
    assert client_ip(mk("10.0.0.1", "1.2.3.4")) == "1.2.3.4"
    assert client_ip(mk("10.0.0.1", "9.9.9.9, 1.2.3.4, 10.0.0.7")) == "1.2.3.4"
    assert client_ip(mk("8.8.8.8", "1.2.3.4")) == "8.8.8.8"
