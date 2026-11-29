"""Audit P0-13: room booking with tz-aware datetimes, route shadowing, validation."""
from datetime import timedelta

from app.core.time import utcnow_naive


def _room(client, hdr, **kw):
    body = {"name": "Board", "capacity": 8}
    body.update(kw)
    return client.post("/api/v1/rooms", json=body, headers=hdr)


def _iso_z(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def test_hr_can_create_room_and_validation(client, hr_auth_headers, auth_headers):
    assert _room(client, hr_auth_headers).status_code == 200
    assert _room(client, hr_auth_headers, capacity=-5).status_code == 422
    assert _room(client, hr_auth_headers, name="").status_code == 422
    assert _room(client, auth_headers).status_code == 403


def test_book_with_z_suffix_does_not_500_and_conflicts_detected(client, hr_auth_headers, auth_headers):
    rid = _room(client, hr_auth_headers).json()["id"]
    start = utcnow_naive() + timedelta(days=2)
    body = {"room_id": rid, "title": "Sync", "start_time": _iso_z(start), "end_time": _iso_z(start + timedelta(hours=1))}
    r = client.post("/api/v1/rooms/book", json=body, headers=auth_headers)
    assert r.status_code == 200, r.text
    # an overlapping tz-aware request with an offset is a conflict, not a 500
    off = (start + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    body2 = dict(body, start_time=off, end_time=_iso_z(start + timedelta(hours=2)))
    assert client.post("/api/v1/rooms/book", json=body2, headers=auth_headers).status_code == 409


def test_booking_duration_limited(client, hr_auth_headers, auth_headers):
    rid = _room(client, hr_auth_headers).json()["id"]
    start = utcnow_naive() + timedelta(days=2)
    body = {"room_id": rid, "title": "Long", "start_time": _iso_z(start), "end_time": _iso_z(start + timedelta(days=3650))}
    assert client.post("/api/v1/rooms/book", json=body, headers=auth_headers).status_code == 400


def test_bookings_list_not_shadowed_by_room_id(client, hr_auth_headers, auth_headers):
    r = client.get("/api/v1/rooms/bookings", headers=hr_auth_headers)
    assert r.status_code == 200 and r.json() == []
    assert client.get("/api/v1/rooms/bookings", headers=auth_headers).status_code == 403
