"""Audit P0-3 / P1-21: integration sync needs HR, never fabricates results."""


def test_employee_cannot_trigger_syncs(client, auth_headers):
    for path, prov in (("hrms", "workday_hrms"), ("payroll", "adp_payroll")):
        r = client.post(f"/api/v1/integrations/{path}/sync", headers=auth_headers,
                        json={"provider": prov, "dry_run": False})
        assert r.status_code == 403


def test_unconfigured_sync_is_501_not_fake_ok(client, hr_auth_headers):
    r = client.post("/api/v1/integrations/payroll/sync", headers=hr_auth_headers,
                    json={"provider": "adp_payroll", "dry_run": False})
    assert r.status_code == 501
    assert "records_seen" not in r.json()


def test_live_failure_does_not_fall_back_to_stub(client, hr_auth_headers, monkeypatch):
    from app.api.v1 import integrations as api
    monkeypatch.setenv("WORKDAY_BASE_URL", "https://workday.example.com")
    monkeypatch.setenv("WORKDAY_API_TOKEN", "t")
    def boom(**kw):
        raise RuntimeError("secret internal detail")
    monkeypatch.setattr(api, "_run_live_sync", boom)
    r = client.post("/api/v1/integrations/hrms/sync", headers=hr_auth_headers,
                    json={"provider": "workday_hrms", "dry_run": True})
    assert r.status_code == 502
    assert "secret internal detail" not in r.text


def test_providers_report_not_configured(client, auth_headers):
    rows = {r["key"]: r for r in client.get("/api/v1/integrations/providers", headers=auth_headers).json()}
    assert rows["adp_payroll"]["status"] == "not_configured"
    assert rows["google_calendar"]["status"] == "not_configured"


def test_oauth_unconfigured_501_and_redirect_allowlist(client, auth_headers, monkeypatch):
    r = client.get("/api/v1/integrations/calendar/google/auth", headers=auth_headers,
                   params={"redirect_uri": "http://localhost:3000/cb"})
    assert r.status_code == 501
    from app.config import settings
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "gid")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "gs")
    r = client.get("/api/v1/integrations/calendar/google/auth", headers=auth_headers,
                   params={"redirect_uri": "http://evil.com/cb"})
    assert r.status_code == 400
