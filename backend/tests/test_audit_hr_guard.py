"""Audit P0-8: /hr/* re-checks the account in the DB."""
from app.models.user import UserRole, UserStatus


def test_hr_routes_work_for_active_hr(client, hr_auth_headers):
    assert client.get("/hr/auth-check", headers=hr_auth_headers).json()["role"] == "hr"
    r = client.get("/hr/session", headers=hr_auth_headers)
    assert r.status_code == 200 and r.json()["role"] == "hr"


def test_deactivated_hr_token_rejected(client, db, hr_user, hr_auth_headers):
    hr_user.status = UserStatus.inactive
    db.commit()
    assert client.get("/hr/auth-check", headers=hr_auth_headers).status_code == 403
    assert client.get("/hr/dashboard", headers=hr_auth_headers).status_code == 403
    assert client.get("/hr/session", headers=hr_auth_headers).status_code == 401


def test_demoted_hr_token_rejected(client, db, hr_user, hr_auth_headers):
    hr_user.role = UserRole.employee
    db.commit()
    assert client.get("/hr/auth-check", headers=hr_auth_headers).status_code == 403
    assert client.get("/hr/dashboard", headers=hr_auth_headers).status_code == 403


def test_employee_token_with_forged_role_is_not_hr(client, db, test_user):
    from app.auth import create_access_token
    tok = create_access_token({"sub": str(test_user.id), "role": "hr"})  # claim lies
    assert client.get("/hr/auth-check", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
