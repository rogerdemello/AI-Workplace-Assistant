"""Audit P0-14: manager/department PATCH no longer 500s; departments API; role guards."""
import uuid


def _mk(db, email, role="employee"):
    from app.models.user import User, UserRole, UserStatus
    u = User(email=email, name=email.split("@")[0], hashed_password="x", role=UserRole(role), status=UserStatus.active)
    db.add(u); db.commit(); db.refresh(u)
    return u


def test_patch_manager_valid_invalid_self_cycle(client, db, hr_auth_headers):
    a, b = _mk(db, "a@x.com"), _mk(db, "b@x.com", "manager")
    r = client.patch(f"/api/v1/users/{a.id}", json={"manager_id": str(b.id)}, headers=hr_auth_headers)
    assert r.status_code == 200, r.text
    db.refresh(a)
    assert a.manager_id == b.id
    assert client.patch(f"/api/v1/users/{a.id}", json={"manager_id": "not-a-uuid"}, headers=hr_auth_headers).status_code == 422
    assert client.patch(f"/api/v1/users/{a.id}", json={"manager_id": str(a.id)}, headers=hr_auth_headers).status_code == 422
    assert client.patch(f"/api/v1/users/{a.id}", json={"manager_id": str(uuid.uuid4())}, headers=hr_auth_headers).status_code == 422
    # cycle: b -> a while a -> b
    assert client.patch(f"/api/v1/users/{b.id}", json={"manager_id": str(a.id)}, headers=hr_auth_headers).status_code == 422
    # clearing works
    assert client.patch(f"/api/v1/users/{a.id}", json={"manager_id": ""}, headers=hr_auth_headers).status_code == 200


def test_patch_duplicate_email_is_409(client, db, hr_auth_headers, hr_user):
    a = _mk(db, "a@x.com")
    r = client.patch(f"/api/v1/users/{a.id}", json={"email": hr_user.email.upper()}, headers=hr_auth_headers)
    assert r.status_code == 409


def test_departments_crud_and_assignment(client, db, hr_auth_headers, auth_headers):
    r = client.post("/api/v1/departments", json={"name": "Engineering"}, headers=hr_auth_headers)
    assert r.status_code == 201
    did = r.json()["id"]
    assert client.post("/api/v1/departments", json={"name": "engineering"}, headers=hr_auth_headers).status_code == 409
    assert client.post("/api/v1/departments", json={"name": "X"}, headers=auth_headers).status_code == 403
    assert client.get("/api/v1/departments", headers=auth_headers).status_code == 200
    a = _mk(db, "a@x.com")
    assert client.patch(f"/api/v1/users/{a.id}", json={"department_id": str(did)}, headers=hr_auth_headers).status_code == 200
    assert client.patch(f"/api/v1/users/{a.id}", json={"department_id": "zzz"}, headers=hr_auth_headers).status_code == 422
    assert client.get("/api/v1/departments", headers=auth_headers).json()[0]["member_count"] == 1
    assert client.delete(f"/api/v1/departments/{did}", headers=hr_auth_headers).status_code == 409


def test_hr_cannot_mint_admin_or_demote_self(client, db, hr_auth_headers, hr_user):
    r = client.post("/api/v1/users", json={"name": "N", "email": "n@x.com", "role": "admin"}, headers=hr_auth_headers)
    assert r.status_code == 403
    assert client.patch(f"/api/v1/users/{hr_user.id}", json={"status": "inactive"}, headers=hr_auth_headers).status_code == 400
    a = _mk(db, "a@x.com")
    assert client.patch(f"/api/v1/users/{a.id}", json={"role": "admin"}, headers=hr_auth_headers).status_code == 403


def test_admin_can_create_admin_and_list_inactive(client, db, admin_auth_headers, hr_auth_headers):
    r = client.post("/api/v1/users", json={"name": "N", "email": "n@x.com", "role": "admin"}, headers=admin_auth_headers)
    assert r.status_code == 201
    uid = r.json()["id"]
    client.patch(f"/api/v1/users/{uid}", json={"status": "inactive"}, headers=admin_auth_headers)
    active = [u["email"] for u in client.get("/api/v1/users", headers=hr_auth_headers).json()]
    assert "n@x.com" not in active
    allu = [u["email"] for u in client.get("/api/v1/users?status=all&q=N@x", headers=hr_auth_headers).json()]
    assert allu == ["n@x.com"]
