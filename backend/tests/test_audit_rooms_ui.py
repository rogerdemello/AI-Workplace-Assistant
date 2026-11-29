"""Rooms admin UI support: inactive rooms hidden from employees, unique names."""


def _room(client, hdr, **kw):
    body = {"name": "Atlas", "capacity": 6}
    body.update(kw)
    return client.post("/api/v1/rooms", json=body, headers=hdr)


def test_duplicate_active_room_name_rejected(client, hr_auth_headers):
    assert _room(client, hr_auth_headers).status_code == 200
    assert _room(client, hr_auth_headers, name="atlas ").status_code == 409
    other = _room(client, hr_auth_headers, name="Borealis").json()
    r = client.patch(f"/api/v1/rooms/{other['id']}", json={"name": "ATLAS"}, headers=hr_auth_headers)
    assert r.status_code == 409
    # renaming to its own name is fine
    assert client.patch(f"/api/v1/rooms/{other['id']}", json={"name": "Borealis", "capacity": 9},
                        headers=hr_auth_headers).status_code == 200


def test_deactivated_name_can_be_reused(client, hr_auth_headers):
    first = _room(client, hr_auth_headers).json()
    client.patch(f"/api/v1/rooms/{first['id']}", json={"is_active": False}, headers=hr_auth_headers)
    assert _room(client, hr_auth_headers).status_code == 200


def test_include_inactive_is_hr_only(client, hr_auth_headers, auth_headers):
    rid = _room(client, hr_auth_headers).json()["id"]
    client.patch(f"/api/v1/rooms/{rid}", json={"is_active": False}, headers=hr_auth_headers)
    hr_ids = [r["id"] for r in client.get("/api/v1/rooms?include_inactive=true", headers=hr_auth_headers).json()]
    emp_ids = [r["id"] for r in client.get("/api/v1/rooms?include_inactive=true", headers=auth_headers).json()]
    assert rid in hr_ids and rid not in emp_ids
    assert rid not in [r["id"] for r in client.get("/api/v1/rooms", headers=hr_auth_headers).json()]
