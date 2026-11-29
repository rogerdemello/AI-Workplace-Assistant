"""Audit P0-12: dashboards must not silently cover only the first 200 employees."""
import uuid
from datetime import timedelta

from app.auth import create_access_token
from app.core.time import utcnow_naive
from app.models.user import User, UserRole, UserStatus


def test_manager_sees_report_beyond_first_200(client, db):
    now = utcnow_naive()
    manager = User(id=uuid.uuid4(), email="m@example.com", name="M", hashed_password="x",
                   role=UserRole.manager, status=UserStatus.active, updated_at=now)
    old_report = User(id=uuid.uuid4(), email="old@example.com", name="Old", hashed_password="x",
                      role=UserRole.employee, status=UserStatus.active, manager_id=manager.id,
                      updated_at=now - timedelta(days=400))
    db.add_all([manager, old_report])
    db.bulk_save_objects([
        User(id=uuid.uuid4(), email=f"e{i}@example.com", name=f"E{i}", hashed_password="x",
             role=UserRole.employee, status=UserStatus.active, updated_at=now)
        for i in range(230)
    ])
    db.commit()
    hdr = {"Authorization": "Bearer " + create_access_token({"sub": str(manager.id), "role": "manager"})}
    rows = client.get("/api/v1/analytics/manager/team", headers=hdr).json()
    assert [r["id"] for r in rows] == [str(old_report.id)]


def test_report_who_is_a_manager_is_included(client, db):
    boss = User(id=uuid.uuid4(), email="b@example.com", name="B", hashed_password="x",
                role=UserRole.manager, status=UserStatus.active)
    sub_mgr = User(id=uuid.uuid4(), email="s@example.com", name="S", hashed_password="x",
                   role=UserRole.manager, status=UserStatus.active, manager_id=boss.id)
    db.add_all([boss, sub_mgr]); db.commit()
    hdr = {"Authorization": "Bearer " + create_access_token({"sub": str(boss.id), "role": "manager"})}
    rows = client.get("/api/v1/analytics/manager/team", headers=hdr).json()
    assert [r["id"] for r in rows] == [str(sub_mgr.id)]
