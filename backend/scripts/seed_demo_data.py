"""Demo data for Data Assist (attendance, payslips, holidays, career/learning).

Seeds emp1@mark.ai with ~2 months of attendance, 3 payslips and a few skills, plus
company-wide 2026 holidays (India + global), one engineering career track and a
small course catalogue. Idempotent: everything goes through the same validated
upsert the HR import endpoints use.

Called from ``seed_dummy_users``; can also be run alone:

  python -m scripts.seed_demo_data
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

EMPLOYEE_EMAIL = "emp1@mark.ai"

HOLIDAYS_2026 = [
    ("2026-01-01", "New Year's Day", "ALL", False),
    ("2026-01-26", "Republic Day", "IN", False),
    ("2026-03-04", "Holi", "IN", False),
    ("2026-03-21", "Eid al-Fitr", "IN", True),
    ("2026-04-03", "Good Friday", "ALL", False),
    ("2026-05-01", "Labour Day", "ALL", False),
    ("2026-08-15", "Independence Day", "IN", False),
    ("2026-10-02", "Gandhi Jayanti", "IN", False),
    ("2026-10-20", "Dussehra", "IN", False),
    ("2026-11-08", "Diwali", "IN", False),
    ("2026-12-25", "Christmas Day", "ALL", False),
    ("2026-12-31", "Year-end Shutdown", "ALL", True),
]

CAREER_LEVELS = [
    ("Engineering", "Engineer", 1, "Builds and ships well-scoped features.",
     [{"skill": "Python", "level": 3}, {"skill": "Testing", "level": 2}, {"skill": "Communication", "level": 2}]),
    ("Engineering", "Senior Engineer", 2, "Owns features end to end and mentors others.",
     [{"skill": "Python", "level": 4}, {"skill": "System design", "level": 3}, {"skill": "Testing", "level": 4},
      {"skill": "Mentoring", "level": 3}, {"skill": "Communication", "level": 3}]),
    ("Engineering", "Staff Engineer", 3, "Sets technical direction across teams.",
     [{"skill": "System design", "level": 5}, {"skill": "Mentoring", "level": 4}, {"skill": "Communication", "level": 4}]),
]

COURSES = [
    ("Designing Data-Intensive Systems", "System design", 3, "Internal Academy", 18.0),
    ("Advanced System Design Workshop", "System design", 4, "Internal Academy", 24.0),
    ("Test-Driven Development in Practice", "Testing", 4, "Udemy", 10.0),
    ("Mentoring Engineers 101", "Mentoring", 3, "LinkedIn Learning", 6.0),
    ("Advanced Python Patterns", "Python", 4, "Coursera", 14.0),
    ("Clear Technical Communication", "Communication", 3, "LinkedIn Learning", 4.0),
]

SKILLS = [("Python", 4), ("System design", 2), ("Testing", 3), ("Communication", 3)]


def _attendance_rows(today: date) -> list:
    start = date(today.year, today.month, 1)
    start = date(start.year - 1, 12, 1) if start.month == 1 else date(start.year, start.month - 1, 1)
    holidays = {date.fromisoformat(d) for d, *_ in HOLIDAYS_2026}
    rows, d = [], start
    while d <= today:
        if d.weekday() < 5:
            iso = d.isoformat()
            if d in holidays:
                rows.append({"employee_email": EMPLOYEE_EMAIL, "date": iso, "status": "holiday"})
            elif d.day == 9:
                rows.append({"employee_email": EMPLOYEE_EMAIL, "date": iso, "status": "leave"})
            elif d.day == 17:
                rows.append({"employee_email": EMPLOYEE_EMAIL, "date": iso, "status": "absent"})
            else:
                wfh = d.weekday() == 4
                cin, cout = f"09:{(d.day * 7) % 40 + 5:02d}", f"18:{(d.day * 11) % 45 + 5:02d}"
                rows.append({"employee_email": EMPLOYEE_EMAIL, "date": iso,
                             "status": "wfh" if wfh else "present", "check_in": cin, "check_out": cout})
        d += timedelta(days=1)
    return rows


def _payslip_rows(today: date) -> list:
    rows, y, m = [], today.year, today.month
    for i in range(3):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        gross = 100000 + 2500 * (2 - i)
        rows.append({
            "employee_email": EMPLOYEE_EMAIL, "month": f"{y}-{m:02d}", "gross": gross,
            "deductions": {"Provident Fund": 12000, "Income Tax": 8500 + 100 * (2 - i), "Professional Tax": 200},
            "currency": "INR", "status": "published",
        })
    return rows


def seed_demo_data(db, today: date | None = None) -> None:
    from app.models.user import User
    from app.services.data_assist import import_rows

    today = today or date.today()
    if not db.query(User).filter(User.email == EMPLOYEE_EMAIL).first():
        print(f"SKIP demo data: {EMPLOYEE_EMAIL} does not exist")
        return
    from app.models.room import Room

    for name, capacity, location, facilities in [
        ("Orchid", 8, "Floor 2", ["screen", "whiteboard"]),
        ("Lotus", 4, "Floor 2", ["screen"]),
        ("Banyan", 20, "Floor 3", ["projector", "video-conferencing"]),
    ]:
        if not db.query(Room).filter(Room.name == name).first():
            db.add(Room(name=name, capacity=capacity, location=location, facilities=facilities, is_active=True))
    db.commit()

    holidays = [{"date": d, "name": n, "region": r, "optional": o} for d, n, r, o in HOLIDAYS_2026]
    career = (
        [{"kind": "level", "track": t, "title": n, "rank": r, "description": ds, "required_skills": sk}
         for t, n, r, ds, sk in CAREER_LEVELS]
        + [{"kind": "course", "title": t, "skill": s, "level": lv, "provider": p, "duration_hours": h}
           for t, s, lv, p, h in COURSES]
        + [{"kind": "skill", "employee_email": EMPLOYEE_EMAIL, "skill": s, "proficiency": p} for s, p in SKILLS]
    )
    for kind, rows in (("holidays", holidays), ("attendance", _attendance_rows(today)),
                       ("payslips", _payslip_rows(today)), ("career", career)):
        res = import_rows(db, kind, rows)
        print(f"OK: demo {kind}: {res['created']} created, {res['updated']} updated, {len(res['errors'])} errors")


if __name__ == "__main__":
    import app.models  # noqa: F401
    from app.database import SessionLocal

    session = SessionLocal()
    try:
        seed_demo_data(session)
    finally:
        session.close()
