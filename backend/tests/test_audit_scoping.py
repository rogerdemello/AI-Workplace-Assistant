"""Regression tests for audit P0-2 (manager scoping to direct reports)."""
from app.auth import create_access_token, hash_password
from app.models.user import User, UserRole, UserStatus


def _hdr(u):
    return {"Authorization": "Bearer " + create_access_token({"sub": str(u.id), "role": u.role.value})}


def _mgr(db, email):
    m = User(email=email, name="M", hashed_password=hash_password("x" * 10), role=UserRole.manager, status=UserStatus.active)
    db.add(m); db.commit(); db.refresh(m)
    return m


def test_manager_mood_scoped_to_reports_and_notes_hidden(client, db, test_user, auth_headers, manager_user):
    other = _mgr(db, "other-mgr@example.com")
    test_user.manager_id = manager_user.id
    db.commit()
    r = client.post("/api/v1/mood", json={"mood_emoji": "😔", "mood_score": 20, "note": "PRIVATE"}, headers=auth_headers)
    assert r.status_code == 201

    ok = client.get(f"/api/v1/mood/{test_user.id}", headers=_hdr(manager_user))
    assert ok.status_code == 200 and ok.json() and ok.json()[0]["note"] is None
    assert "PRIVATE" not in ok.text
    assert client.get(f"/api/v1/mood/{test_user.id}/trend", headers=_hdr(manager_user)).status_code == 200

    assert client.get(f"/api/v1/mood/{test_user.id}", headers=_hdr(other)).status_code == 403
    assert client.get(f"/api/v1/mood/{test_user.id}/trend", headers=_hdr(other)).status_code == 403
    assert client.get(f"/api/v1/appreciation/user/{test_user.id}", headers=_hdr(other)).status_code == 403
    assert client.get(f"/api/v1/appreciation/user/{test_user.id}", headers=_hdr(manager_user)).status_code == 200


def test_hr_sees_note_and_days_validated(client, test_user, auth_headers, hr_auth_headers):
    client.post("/api/v1/mood", json={"mood_emoji": "😔", "mood_score": 20, "note": "PRIVATE"}, headers=auth_headers)
    r = client.get(f"/api/v1/mood/{test_user.id}", headers=hr_auth_headers)
    assert r.json()[0]["note"] == "PRIVATE"
    assert client.get(f"/api/v1/mood/{test_user.id}?days=100000", headers=hr_auth_headers).status_code == 422
    assert client.get(f"/api/v1/mood/{test_user.id}?days=0", headers=hr_auth_headers).status_code == 422


def test_appreciation_rejects_self_and_unknown(client, test_user, auth_headers):
    import uuid
    assert client.post("/api/v1/appreciation", json={"to_user_id": str(test_user.id), "message": "hi"}, headers=auth_headers).status_code == 400
    assert client.post("/api/v1/appreciation", json={"to_user_id": str(uuid.uuid4()), "message": "hi"}, headers=auth_headers).status_code == 404
