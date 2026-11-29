"""Data Assist chat answers: real rows, honest 'no data yet', own-data only, no dumps."""

import uuid
from datetime import date, timedelta

import pytest

from app.auth import create_access_token, hash_password
from app.models.data_assist import (
    AttendanceRecord, CareerLevel, CompanyHoliday, EmployeeSkill, LearningCourse, Payslip,
)
from app.models.user import User, UserRole, UserStatus


@pytest.fixture(params=["fast", "mock_nonfast"])
def mode(request, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "FAST_CHAT_MODE", request.param == "fast")
    monkeypatch.setattr(settings, "AI_USE_MOCK", request.param != "fast")


def _say(client, headers, text):
    r = client.post("/api/v1/chat/message", headers=headers, json={"message": text})
    assert r.status_code == 200, r.text
    return r.json()


def _other(db):
    u = User(id=uuid.uuid4(), email="other@x.com", name="Other", hashed_password=hash_password("pw123456"),
             role=UserRole.employee, status=UserStatus.active)
    db.add(u)
    db.commit()
    return u


def _first_weekdays(n):
    d, out = date.today().replace(day=1), []
    while len(out) < n and d <= date.today():
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def test_days_worked_with_no_data_is_honest(client, auth_headers, mode):
    body = _say(client, auth_headers, "how many days did I work this month")
    assert body["advisor"]["key"] == "attendance"
    low = body["response"].lower()
    assert "don't have any attendance records" in low
    assert "you worked 0" not in low and "hours" not in low and "in office" not in low


def test_days_worked_from_real_rows_only_own(client, db, test_user, auth_headers, mode):
    days = _first_weekdays(3)
    if len(days) < 3:
        pytest.skip("not enough elapsed weekdays this month")
    other = _other(db)
    for d, st in zip(days, ("present", "wfh", "absent")):
        db.add(AttendanceRecord(user_id=test_user.id, work_date=d, status=st, hours=8.0 if st != "absent" else None))
    for d in days:  # someone else's rows must not leak in
        db.add(AttendanceRecord(user_id=other.id, work_date=d, status="present", hours=8.0))
    db.commit()
    body = _say(client, auth_headers, "How many days did I work this month?")
    assert "you worked 2 days" in body["response"]
    assert "1 in office" in body["response"] and "1 work from home" in body["response"]
    assert "1 absent" in body["response"] and "16 hours" in body["response"]


def test_next_holiday_from_real_rows(client, db, auth_headers, mode):
    today = date.today()
    db.add_all([
        CompanyHoliday(holiday_date=today - timedelta(days=5), name="Past Day", region="ALL"),
        CompanyHoliday(holiday_date=today + timedelta(days=10), name="Founders Day", region="IN"),
        CompanyHoliday(holiday_date=today + timedelta(days=30), name="Later Day", region="ALL"),
    ])
    db.commit()
    body = _say(client, auth_headers, "when is my next holiday")
    assert body["advisor"]["key"] == "attendance"
    r = body["response"]
    assert "Founders Day (IN)" in r and "in 10 days" in r and "Later Day" in r and "Past Day" not in r


def test_holiday_with_empty_calendar_is_honest(client, auth_headers, mode):
    low = _say(client, auth_headers, "when is my next holiday").get("response", "").lower()
    assert "holiday calendar" in low and "don't have" in low


def test_last_payslip_is_summarised_not_dumped(client, db, test_user, auth_headers, mode):
    other = _other(db)
    ded = {"Provident Fund": 12000, "Income Tax": 8000, "Professional Tax": 200, "Insurance": 500}
    db.add(Payslip(user_id=test_user.id, pay_month=date(2026, 9, 1), gross=90000, deductions={"X": 1},
                   total_deductions=1, net=89999, currency="INR"))
    db.add(Payslip(user_id=test_user.id, pay_month=date(2026, 10, 1), gross=100000, deductions=ded,
                   total_deductions=20700, net=79300, currency="INR"))
    db.add(Payslip(user_id=test_user.id, pay_month=date(2026, 11, 1), gross=1, deductions={}, total_deductions=0,
                   net=1, currency="INR", status="draft"))  # drafts are invisible
    db.add(Payslip(user_id=other.id, pay_month=date(2026, 12, 1), gross=555555, deductions={}, total_deductions=0,
                   net=555555, currency="INR"))
    db.commit()
    body = _say(client, auth_headers, "show my last payslip")
    r = body["response"]
    assert body["advisor"]["key"] == "payroll"
    assert "October 2026" in r and "79,300.00" in r and "100,000.00" in r and "20,700.00" in r
    assert "555,555" not in r and "November" not in r
    assert "Provident Fund" in r and "Income Tax" in r      # top two only
    assert "Insurance" not in r and "Professional Tax" not in r
    assert "September 2026" in _say(client, auth_headers, "payslip for september")["response"]
    assert "don't have a published payslip for July" in _say(client, auth_headers, "payslip for july")["response"]


def test_payslip_with_no_rows_is_honest(client, auth_headers, mode):
    r = _say(client, auth_headers, "show my last payslip")["response"].lower()
    assert "no payslips on file" in r and "mock response" not in r


def test_ctc_still_never_invented_even_with_payslips(client, db, test_user, auth_headers, mode):
    db.add(Payslip(user_id=test_user.id, pay_month=date(2026, 10, 1), gross=100000, deductions={},
                   total_deductions=0, net=100000, currency="INR"))
    db.commit()
    r = _say(client, auth_headers, "How much is my CTC and when will my increment happen?")["response"]
    assert "won't guess" in r and "100,000" not in r


def _career(db, user):
    db.add_all([
        CareerLevel(track="Eng", title="Engineer", rank=1, required_skills=[{"skill": "Python", "level": 3}]),
        CareerLevel(track="Eng", title="Senior Engineer", rank=2,
                    required_skills=[{"skill": "Python", "level": 4}, {"skill": "System design", "level": 3}]),
        LearningCourse(title="SysDesign 101", skill="System design", level=3, duration_hours=12, provider="Acme"),
        EmployeeSkill(user_id=user.id, skill="Python", proficiency=4),
    ])
    db.commit()


def test_career_skills_gap_from_real_rows(client, db, test_user, auth_headers, mode):
    _career(db, test_user)
    body = _say(client, auth_headers, "what skills should I build for senior engineer")
    assert body["advisor"]["key"] == "career"
    r = body["response"]
    assert "Senior Engineer" in r and "System design (you're at 0, need 3)" in r
    assert "SysDesign 101" in r and "12h" in r
    assert "Python (" not in r.split("Suggested")[0]  # already met, not listed as a gap


def test_career_without_framework_says_no_data(client, auth_headers, mode):
    r = _say(client, auth_headers, "what skills should I build for senior engineer")["response"].lower()
    assert "no career framework" in r and "mock response" not in r
