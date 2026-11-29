"""Data Assist API: self-service reads, IDOR/scope rules, HR import, audit trail."""

import uuid
from datetime import date

import pytest

from app.auth import create_access_token, hash_password
from app.models.audit_log import AuditLog
from app.models.data_assist import AttendanceRecord, Payslip
from app.models.user import User, UserRole, UserStatus

MONTH = date.today().strftime("%Y-%m")
TODAY = date.today().isoformat()


def _mk(db, email, role=UserRole.employee, manager=None, code=None, designation=None):
    u = User(id=uuid.uuid4(), email=email, name=email.split("@")[0], hashed_password=hash_password("pw123456"),
             role=role, status=UserStatus.active, manager_id=manager.id if manager else None,
             employee_id=code, designation=designation)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _h(user):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(user.id), 'role': user.role.value})}"}


@pytest.fixture
def people(db, hr_user, manager_user):
    a = _mk(db, "a@x.com", manager=manager_user, code="A-1")
    b = _mk(db, "b@x.com", code="B-1")  # not managed by manager_user
    return a, b


def _payslip(db, user, month="2026-10-01", net=90000, status="published"):
    p = Payslip(user_id=user.id, pay_month=date.fromisoformat(month), gross=100000,
                deductions={"Income Tax": 10000}, total_deductions=10000, net=net, currency="INR", status=status)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


# ------------------------------------------------------------------ self-service
def test_requires_auth(client):
    for path in ("/me/attendance", "/me/attendance/summary", "/me/payslips", "/holidays", "/me/career"):
        assert client.get(f"/api/v1{path}").status_code in (401, 403)


def test_empty_state_reports_no_data(client, people):
    a, _ = people
    r = client.get("/api/v1/me/attendance", headers=_h(a))
    assert r.status_code == 200 and r.json()["has_data"] is False and r.json()["records"] == []
    s = client.get("/api/v1/me/attendance/summary", headers=_h(a)).json()
    assert s["has_data"] is False and s["days_worked"] == 0
    assert client.get("/api/v1/me/payslips", headers=_h(a)).json() == {"has_data": False, "payslips": []}
    assert client.get("/api/v1/holidays", headers=_h(a)).json()["has_data"] is False
    c = client.get("/api/v1/me/career", headers=_h(a)).json()
    assert c["has_data"] is False and c["skills_gap"] == []


def test_attendance_month_and_summary(client, db, people):
    a, b = people
    for d, st, h in (("2026-03-02", "present", 8.0), ("2026-03-03", "wfh", 7.0), ("2026-03-04", "absent", None),
                     ("2026-03-05", "half_day", 4.0)):
        db.add(AttendanceRecord(user_id=a.id, work_date=date.fromisoformat(d), status=st, hours=h))
    db.add(AttendanceRecord(user_id=b.id, work_date=date(2026, 3, 2), status="present", hours=9.0))
    db.commit()
    r = client.get("/api/v1/me/attendance?month=2026-03", headers=_h(a)).json()
    assert [x["date"] for x in r["records"]] == ["2026-03-02", "2026-03-03", "2026-03-04", "2026-03-05"]
    s = client.get("/api/v1/me/attendance/summary?month=2026-03", headers=_h(a)).json()
    assert s["days_worked"] == 2.5 and s["absent"] == 1 and s["wfh"] == 1 and s["total_hours"] == 19.0
    assert client.get("/api/v1/me/attendance?month=2026-13", headers=_h(a)).status_code == 422
    assert client.get("/api/v1/me/attendance?month=garbage", headers=_h(a)).status_code == 422


# ------------------------------------------------------------------ payslip IDOR
def test_employee_cannot_read_another_employees_payslip(client, db, people):
    a, b = people
    pb = _payslip(db, b)
    pa = _payslip(db, a, net=85000)
    # list only shows own
    ids = [p["id"] for p in client.get("/api/v1/me/payslips", headers=_h(a)).json()["payslips"]]
    assert ids == [str(pa.id)]
    # direct id access to B's payslip -> 404, indistinguishable from nonexistent
    r = client.get(f"/api/v1/me/payslips/{pb.id}", headers=_h(a))
    assert r.status_code == 404
    assert r.json() == client.get(f"/api/v1/me/payslips/{uuid.uuid4()}", headers=_h(a)).json()
    assert str(pb.id) not in r.text and "90000" not in r.text
    assert client.get(f"/api/v1/me/payslips/{pa.id}", headers=_h(a)).json()["net"] == 85000.0


def test_manager_and_peer_cannot_see_payslips_but_hr_can_verify(client, db, people, manager_user, hr_user):
    a, _ = people
    _payslip(db, a)
    _payslip(db, a, month="2026-11-01", status="draft")
    url = f"/api/v1/data-assist/employees/{a.id}/payslips"
    assert client.get(url, headers=_h(manager_user)).status_code == 403
    assert client.get(url, headers=_h(a)).status_code == 403
    rows = client.get(url, headers=_h(hr_user)).json()["payslips"]
    assert {r["status"] for r in rows} == {"published", "draft"}
    # drafts never reach the employee
    mine = client.get("/api/v1/me/payslips", headers=_h(a)).json()["payslips"]
    assert [p["status"] for p in mine] == ["published"]


def test_payslip_detail_shape(client, db, people):
    a, _ = people
    p = _payslip(db, a)
    d = client.get(f"/api/v1/me/payslips/{p.id}", headers=_h(a)).json()
    assert d["month"] == "2026-10" and d["gross"] == 100000.0 and d["net"] == 90000.0
    assert d["deductions"] == [{"name": "Income Tax", "amount": 10000.0}] and d["currency"] == "INR"
    assert "deductions" not in client.get("/api/v1/me/payslips", headers=_h(a)).json()["payslips"][0]


# ------------------------------------------------------------------ attendance scope
def test_attendance_scope_for_managers(client, db, people, manager_user, hr_user):
    a, b = people
    db.add(AttendanceRecord(user_id=a.id, work_date=date(2026, 3, 2), status="present", hours=8))
    db.add(AttendanceRecord(user_id=b.id, work_date=date(2026, 3, 2), status="present", hours=8))
    db.commit()
    url = lambda u: f"/api/v1/data-assist/employees/{u.id}/attendance?month=2026-03"  # noqa: E731
    assert client.get(url(a), headers=_h(manager_user)).status_code == 200      # direct report
    assert client.get(url(b), headers=_h(manager_user)).status_code == 404      # not their report
    assert client.get(url(a), headers=_h(hr_user)).status_code == 200
    assert client.get(url(b), headers=_h(hr_user)).status_code == 200
    assert client.get(url(b), headers=_h(a)).status_code == 404                 # peer
    assert client.get(url(a), headers=_h(a)).status_code == 200                 # self
    assert client.get(url(a).replace("attendance?", "attendance/summary?"), headers=_h(manager_user)).status_code == 200
    assert client.get(url(b).replace("attendance?", "attendance/summary?"), headers=_h(manager_user)).status_code == 404
    assert client.get(f"/api/v1/data-assist/employees/{uuid.uuid4()}/attendance", headers=_h(hr_user)).status_code == 404


# ------------------------------------------------------------------ import
def test_import_is_hr_only(client, people, manager_user):
    a, _ = people
    body = {"rows": [{"employee_email": a.email, "date": TODAY, "status": "present"}]}
    assert client.post("/api/v1/data-assist/import/attendance", json=body, headers=_h(a)).status_code == 403
    assert client.post("/api/v1/data-assist/import/attendance", json=body, headers=_h(manager_user)).status_code == 403
    assert client.post("/api/v1/data-assist/import/attendance", json=body).status_code in (401, 403)
    assert client.get("/api/v1/data-assist/status", headers=_h(a)).status_code == 403


def test_attendance_import_json_upsert_and_audit(client, db, people, hr_user):
    a, _ = people
    rows = [
        {"employee_email": a.email, "date": "2026-03-02", "check_in": "09:00", "check_out": "17:30"},
        {"employee_id": "A-1", "date": "2026-03-03", "status": "wfh", "hours": 7.5},
        {"employee_email": "ghost@x.com", "date": "2026-03-03", "status": "present"},
        {"employee_email": a.email, "date": "not-a-date", "status": "present"},
        {"employee_email": a.email, "date": "2026-03-04", "status": "teleported"},
        {"employee_email": a.email, "date": "2026-03-05", "check_in": "10:00", "check_out": "09:00"},
        {"employee_email": a.email, "date": "2026-03-06", "status": "present", "hours": 30},
    ]
    r = client.post("/api/v1/data-assist/import/attendance", json={"rows": rows}, headers=_h(hr_user))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["created"] == 2 and out["updated"] == 0 and len(out["errors"]) == 5 and out["applied"] is True
    assert sorted(e["row"] for e in out["errors"]) == [3, 4, 5, 6, 7]
    rec = db.query(AttendanceRecord).filter(AttendanceRecord.user_id == a.id,
                                            AttendanceRecord.work_date == date(2026, 3, 2)).one()
    assert rec.status == "present" and rec.hours == 8.5
    # idempotent upsert
    rows2 = [{"employee_email": a.email, "date": "2026-03-02", "status": "absent"}]
    out2 = client.post("/api/v1/data-assist/import/attendance", json=rows2, headers=_h(hr_user)).json()
    assert out2["created"] == 0 and out2["updated"] == 1
    assert db.query(AttendanceRecord).filter(AttendanceRecord.user_id == a.id).count() == 2
    # audited without storing row content
    logs = db.query(AuditLog).filter(AuditLog.target_type == "data_assist_import_attendance").all()
    assert len(logs) == 2 and logs[0].actor_id == hr_user.id and logs[0].payload_sha256
    assert "a@x.com" not in (logs[0].path + str(logs[0].target_id))


def test_import_csv_strict_and_dry_run(client, db, people, hr_user):
    a, _ = people
    csv_ok = f"employee_email,date,status,check_in,check_out\n{a.email},2026-04-01,present,09:00,18:00\n"
    h = {**_h(hr_user), "Content-Type": "text/csv"}
    r = client.post("/api/v1/data-assist/import/attendance?dry_run=true", content=csv_ok, headers=h).json()
    assert r["valid"] == 1 and r["applied"] is False and r["created"] == 0
    assert db.query(AttendanceRecord).count() == 0
    assert client.post("/api/v1/data-assist/import/attendance", content=csv_ok, headers=h).json()["created"] == 1
    mixed = csv_ok + f"{a.email},2026-04-02,bogus,,\n"
    r = client.post("/api/v1/data-assist/import/attendance?strict=true", content=mixed.replace("2026-04-01", "2026-04-09"),
                    headers=h).json()
    assert r["applied"] is False and len(r["errors"]) == 1
    assert db.query(AttendanceRecord).count() == 1  # strict wrote nothing


def test_payslip_import_validates_money(client, db, people, hr_user):
    a, _ = people
    rows = [
        {"employee_email": a.email, "month": "2026-09", "gross": 100000,
         "deductions": {"PF": 12000, "Tax": 8000}, "currency": "inr"},
        {"employee_email": a.email, "month": "2026-10", "gross": 100000, "deductions": {"PF": 12000}, "net": 50000},
        {"employee_email": a.email, "month": "2026-11", "gross": -5, "deductions": {}},
        {"employee_email": a.email, "month": "2026-12", "gross": 1000, "deductions": {"PF": 5000}},
        {"employee_email": a.email, "month": "bad", "gross": 1000},
        {"employee_email": a.email, "month": "2026-08", "gross": "90,000", "deduction_provident_fund": "10000",
         "status": "draft"},
    ]
    out = client.post("/api/v1/data-assist/import/payslips", json=rows, headers=_h(hr_user)).json()
    assert out["created"] == 2 and sorted(e["row"] for e in out["errors"]) == [2, 3, 4, 5]
    p = db.query(Payslip).filter(Payslip.pay_month == date(2026, 9, 1)).one()
    assert float(p.net) == 80000.0 and p.currency == "INR" and p.deductions == {"PF": 12000.0, "Tax": 8000.0}
    draft = db.query(Payslip).filter(Payslip.pay_month == date(2026, 8, 1)).one()
    assert draft.status == "draft" and draft.deductions == {"Provident Fund": 10000.0}


def test_holiday_import_and_listing(client, people, hr_user):
    a, _ = people
    rows = [
        {"date": "2026-11-08", "name": "Diwali", "region": "in"},
        {"date": "2026-12-25", "name": "Christmas Day"},
        {"date": "2027-01-01", "name": "New Year", "region": "ALL", "optional": "true"},
        {"date": "2026-12-26", "name": ""},
    ]
    out = client.post("/api/v1/data-assist/import/holidays", json=rows, headers=_h(hr_user)).json()
    assert out["created"] == 3 and len(out["errors"]) == 1
    r = client.get("/api/v1/holidays?year=2026", headers=_h(a)).json()
    assert [h["name"] for h in r["holidays"]] == ["Diwali", "Christmas Day"]
    assert r["holidays"][0]["region"] == "IN" and r["holidays"][0]["weekday"] == "Sunday"
    assert [h["name"] for h in client.get("/api/v1/holidays?year=2026&region=US", headers=_h(a)).json()["holidays"]] == [
        "Christmas Day"]
    assert client.get("/api/v1/holidays?year=1800", headers=_h(a)).status_code == 422


def test_import_rejects_bad_payloads(client, hr_user):
    h = _h(hr_user)
    assert client.post("/api/v1/data-assist/import/nope", json=[], headers=h).status_code == 404
    assert client.post("/api/v1/data-assist/import/holidays", content="{oops", headers=h).status_code == 422
    assert client.post("/api/v1/data-assist/import/holidays", json={"rows": []}, headers=h).status_code == 422
    assert client.post("/api/v1/data-assist/import/holidays", json={"rows": "x"}, headers=h).status_code == 422
    assert client.post("/api/v1/data-assist/import/holidays", json=[1, "a"], headers=h).json()["errors"][0]["row"] == 1


# ------------------------------------------------------------------ career
def _load_career(client, hr_user, a):
    rows = [
        {"kind": "level", "track": "Eng", "title": "Engineer", "rank": 1, "required_skills": "Python:3"},
        {"kind": "level", "track": "Eng", "title": "Senior Engineer", "rank": 2,
         "required_skills": [{"skill": "Python", "level": 4}, {"skill": "System design", "level": 3},
                             {"skill": "Testing", "level": 2}]},
        {"kind": "course", "title": "SysDesign 101", "skill": "System design", "level": 3, "duration_hours": 12},
        {"kind": "course", "title": "SysDesign 0", "skill": "System design", "level": 1},
        {"kind": "course", "title": "Py Pro", "skill": "Python", "level": 5},
        {"kind": "skill", "employee_email": a.email, "skill": "Python", "proficiency": 3},
        {"kind": "skill", "employee_email": a.email, "skill": "Testing", "proficiency": 4},
        {"kind": "bogus"},
    ]
    out = client.post("/api/v1/data-assist/import/career", json=rows, headers=_h(hr_user)).json()
    assert out["created"] == 7 and len(out["errors"]) == 1


def test_career_gap_and_courses(client, db, people, hr_user):
    a, _ = people
    a.designation = "Engineer"
    db.commit()
    _load_career(client, hr_user, a)
    c = client.get("/api/v1/me/career", headers=_h(a)).json()  # defaults to the next level
    assert c["current_level"]["title"] == "Engineer" and c["target_level"]["title"] == "Senior Engineer"
    gaps = {g["skill"]: g for g in c["skills_gap"]}
    assert gaps["Python"]["gap"] == 1 and gaps["System design"]["current"] == 0
    assert [m["skill"] for m in c["skills_met"]] == ["Testing"]
    assert [x["title"] for x in c["suggested_courses"]] == ["Py Pro", "SysDesign 0", "SysDesign 101"]  # gap order; levels above current
    c2 = client.get("/api/v1/me/career?target=senior", headers=_h(a)).json()
    assert c2["target_level"]["title"] == "Senior Engineer"
    assert client.get("/api/v1/me/career?target=astronaut", headers=_h(a)).json()["target_level"] is None


def test_skills_are_self_scoped(client, people):
    a, b = people
    assert client.post("/api/v1/me/skills", json={"skill": "Go", "proficiency": 3}, headers=_h(a)).status_code == 200
    assert client.post("/api/v1/me/skills", json={"skill": "go", "proficiency": 4}, headers=_h(a)).json()["proficiency"] == 4
    assert client.post("/api/v1/me/skills", json={"skill": "Go", "proficiency": 9}, headers=_h(a)).status_code == 422
    assert client.get("/api/v1/me/skills", headers=_h(a)).json()["skills"] == [{"skill": "Go", "proficiency": 4}]
    assert client.get("/api/v1/me/skills", headers=_h(b)).json()["skills"] == []


def test_alembic_single_head():
    from pathlib import Path
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parent.parent / "alembic"))
    assert len(ScriptDirectory.from_config(cfg).get_heads()) == 1
