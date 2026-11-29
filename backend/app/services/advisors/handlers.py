"""Domain handlers behind the advisors that need data, not a flow.

Rules: answer from real tables or say plainly that the data is not available.
No handler fabricates numbers, salaries, holidays, courses or policies.

Real data: ``leave_requests`` plus the Data Assist tables (attendance, payslips,
company holidays, career levels, skills, courses). Every handler reads only the
requesting employee's own rows and says "no data yet" when a table is empty.
"""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from typing import Any, Dict

logger = logging.getLogger(__name__)


def _leave_summary(service: Any) -> str:
    """Approved leave days this calendar month, from real leave records."""
    from ...models.leave_request import LeaveRequest, LeaveStatus

    today = date.today()
    first = date(today.year, today.month, 1)
    rows = (
        service.db.query(LeaveRequest)
        .filter(
            LeaveRequest.user_id == service.user_id,
            LeaveRequest.status == LeaveStatus.approved,
            LeaveRequest.end_date >= first,
            LeaveRequest.start_date <= today,
        )
        .all()
    )
    days = 0
    for r in rows:
        start = max(r.start_date, first)
        end = min(r.end_date, today)
        days += max(0, (end - start).days + 1)
    return f"Your leave records show {days} approved leave day{'s' if days != 1 else ''} so far this month."


def _money(amount: float, currency: str) -> str:
    return f"{currency} {amount:,.2f}"


def _fmt_day(d: date) -> str:
    return f"{d.strftime('%A')}, {d.day} {d.strftime('%B %Y')}"


def _days(n: float) -> str:
    n = int(n) if float(n).is_integer() else n
    return f"{n} day{'s' if n != 1 else ''}"


# ---------------------------------------------------------------- attendance / holidays
def _holiday_answer(service: Any) -> str:
    from ...models.data_assist import CompanyHoliday

    today = date.today()
    upcoming = (
        service.db.query(CompanyHoliday)
        .filter(CompanyHoliday.holiday_date >= today)
        .order_by(CompanyHoliday.holiday_date, CompanyHoliday.name)
        .limit(4)
        .all()
    )
    if not upcoming:
        if service.db.query(CompanyHoliday.id).first() is not None:
            return "I don't see any upcoming company holidays on the calendar. Please check with HR if you expected one."
        return (
            "I don't have a company holiday calendar loaded yet, so I can't tell you the next holiday. "
            "HR can add it, and I can raise that question with HR if you like."
        )

    def line(h: Any) -> str:
        where = "" if (h.region or "ALL").upper() == "ALL" else f" ({h.region})"
        opt = ", optional" if h.is_optional else ""
        return f"{h.name}{where} on {_fmt_day(h.holiday_date)}{opt}"

    first = upcoming[0]
    delta = (first.holiday_date - today).days
    when = "today" if delta == 0 else "tomorrow" if delta == 1 else f"in {delta} days"
    out = f"Your next holiday is {line(first)}, {when}."
    if len(upcoming) > 1:
        out += " After that: " + "; ".join(line(h) for h in upcoming[1:]) + "."
    return out


def _attendance_answer(service: Any, message: str) -> str:
    from .. import data_assist as da

    today = date.today()
    if re.search(r"\blast month\b", (message or "").lower()):
        prev_last = date(today.year, today.month, 1) - timedelta(days=1)
        first, last = da.month_bounds(prev_last.strftime("%Y-%m"))
        label = "Last month"
    else:
        first, last = da.month_bounds(None)
        label = "This month"
    summary = da.attendance_summary(service.db, service.user_id, first, last)
    try:
        leave_line = _leave_summary(service) if label == "This month" else ""
    except Exception:
        logger.warning("Leave summary failed", exc_info=True)
        leave_line = ""
    if not summary["has_data"]:
        return (
            f"I don't have any attendance records for you for {summary['month']} yet, so I can't show how many "
            "days you worked. " + leave_line + " Your manager or HR can share the attendance report, and I can "
            "help with a leave request or a ticket to HR."
        ).strip()
    parts = []
    if summary["present"]:
        parts.append(f"{summary['present']} in office")
    if summary["wfh"]:
        parts.append(f"{summary['wfh']} work from home")
    if summary["half_day"]:
        parts.append(f"{summary['half_day']} half-day")
    detail = f" ({', '.join(parts)})" if parts else ""
    out = f"{label} ({summary['month']}) you worked {_days(summary['days_worked'])}{detail}."
    extras = []
    if summary["absent"]:
        extras.append(f"{summary['absent']} absent")
    if summary["leave"]:
        extras.append(f"{summary['leave']} on leave")
    if summary["holiday"]:
        extras.append(f"{summary['holiday']} holiday")
    if extras:
        out += " Also recorded: " + ", ".join(extras) + "."
    if summary["avg_hours"] is not None:
        out += f" That is {summary['total_hours']:g} hours in total, about {summary['avg_hours']:g} hours per working day."
    out += f" Records cover {summary['records']} day{'s' if summary['records'] != 1 else ''} of the month."
    return out


def handle_attendance(service: Any, message: str) -> str:
    low = (message or "").lower()
    try:
        if re.search(r"\bholidays?\b", low):
            return _holiday_answer(service)
        return _attendance_answer(service, message)
    except Exception:
        logger.warning("Attendance data lookup failed", exc_info=True)
        return (
            "I couldn't read the attendance records just now. Please try again in a moment, or ask HR "
            "for your attendance report."
        )


# ---------------------------------------------------------------- payroll
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
           "september", "october", "november", "december"]
_MONTH_RX = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
    r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b"
)


def _payslip_for_message(service: Any, message: str):
    """Own published payslips only: the requested month if one is named, else the latest."""
    from .. import data_assist as da

    rows = da.own_payslips(service.db, service.user_id, limit=36)
    low = (message or "").lower()
    m = _MONTH_RX.search(low)
    if m:
        idx = next(i for i, name in enumerate(_MONTHS, start=1) if name.startswith(m.group(1)[:3]))
        ym = re.search(r"\b(20\d{2})\b", low)
        hits = [p for p in rows if p.pay_month.month == idx and (not ym or p.pay_month.year == int(ym.group(1)))]
        label = _MONTHS[idx - 1].title() + (f" {ym.group(1)}" if ym else "")
        return (hits[0] if hits else None), label
    return (rows[0] if rows else None), None


def _payslip_summary(p: Any) -> str:
    cur = p.currency
    month = f"{_MONTHS[p.pay_month.month - 1].title()} {p.pay_month.year}"
    ded = sorted(((k, float(v)) for k, v in (p.deductions or {}).items()), key=lambda kv: -kv[1])
    top = ""
    if ded:
        top = " Biggest deductions: " + ", ".join(f"{k} {_money(v, cur)}" for k, v in ded[:2]) + "."
    return (
        f"Your payslip for {month}: net pay {_money(float(p.net), cur)} "
        f"(gross {_money(float(p.gross), cur)}, total deductions {_money(float(p.total_deductions), cur)})."
        + top
        + " Open Payslips in the app for the full breakdown."
    )


def handle_payroll(service: Any, message: str) -> str:
    low = (message or "").lower()
    if re.search(r"\bform 16\b", low):
        return "I can request that document from HR for you. Tell me which document and for what purpose."
    wants_payslip_data = re.search(
        r"\b(payslips?|pay slips?|salary slips?|take[- ]?home|net (?:pay|salary)|last salary|salary credited|"
        r"deductions?|tds|pf|provident fund|tax)\b",
        low,
    )
    if wants_payslip_data:
        try:
            p, named = _payslip_for_message(service, message)
        except Exception:
            logger.warning("Payslip lookup failed", exc_info=True)
            return "I couldn't read your payslips just now. Please try again shortly or ask HR."
        if p is None and named:
            return (
                f"I don't have a published payslip for {named} on file. Open Payslips in the app to see the "
                "months available, or I can raise a question with HR."
            )
        if p is None:
            return (
                "There are no payslips on file for you yet, so I can't show any figures. "
                "I can request a payslip from HR for you. Tell me which month."
            )
        return _payslip_summary(p)
    return (
        "Salary, CTC and increment details aren't available to me in chat, and I won't guess at figures. "
        "Your payslip and HR's compensation team have the accurate numbers. I can show your latest payslip "
        "summary, request a salary certificate, or raise a question with HR. Want me to raise a question with HR?"
    )


# ---------------------------------------------------------------- career
_SKILL_Q = re.compile(
    r"\b(skills?|upskill|learn(?:ing)?|courses?|training|certifications?|what should i (?:build|study))\b", re.I
)


def handle_career(service: Any, message: str) -> str:
    """Skills gap and courses from the career tables; general guidance for other career questions."""
    from ...models.data_assist import CareerLevel, LearningCourse
    from ...models.user import User
    from .. import data_assist as da

    def general() -> str:
        mode = service.flow_context.get("conversation_mode", "chat")
        return service._handle_general_query(message, "neutral", mode)

    if not _SKILL_Q.search(message or ""):
        return general()
    try:
        db = service.db
        levels = db.query(CareerLevel).order_by(CareerLevel.track, CareerLevel.rank).all()
        if not levels:
            has_courses = db.query(LearningCourse.id).first() is not None
            return (
                "No career framework (roles and the skills each one needs) has been loaded for your company yet, "
                "so I can't say which skills a specific role requires"
                + ("." if has_courses else ", and there is no learning catalogue either.")
                + " HR can add them, and I can raise that with HR for you."
            )
        user = db.query(User).filter(User.id == service.user_id).first()
        target = da.find_level(db, message)
        report = da.career_report(db, user, target.title if target else None)
    except Exception:
        logger.warning("Career lookup failed", exc_info=True)
        return general()

    tgt = report["target_level"]
    if not tgt:
        titles = ", ".join(dict.fromkeys(lv.title for lv in levels[:8]))
        return (
            "Tell me which role you are aiming for and I'll compare it with your skills. "
            f"Roles in the career framework include: {titles}."
        )
    cur = report["current_level"]
    head = f"For {tgt['title']}" + (f" (from {cur['title']})" if cur else "")
    note = (
        " I have no skills recorded for you yet, so every skill counts as a gap; you can add your skills in the app."
        if not report["my_skills"]
        else ""
    )
    gaps = report["skills_gap"]
    if not gaps:
        if not report["skills_met"]:
            return f"{head}, the framework lists no required skills yet."
        return f"{head}, you already meet all {len(report['skills_met'])} listed skills. Nice work.{note}"
    gap_txt = "; ".join(f"{g['skill']} (you're at {g['current']}, need {g['required']})" for g in gaps[:5])
    out = f"{head}, build these skills: {gap_txt}."
    if report["skills_met"]:
        out += f" You already meet {len(report['skills_met'])} other required skill(s)."
    courses = report["suggested_courses"][:3]
    if courses:
        out += " Suggested courses: " + "; ".join(
            f"{c['title']} ({c['skill']}, to level {c['level']}"
            + (f", {c['duration_hours']:g}h" if c["duration_hours"] else "")
            + ")"
            for c in courses
        ) + "."
    else:
        out += " There are no catalogue courses for these skills yet."
    return out + note


def handle_it_helpdesk(service: Any, message: str) -> str:
    service.flow_context[service.HR_HANDOFF_KEY] = {
        "question": (message or "").strip()[:500],
        "category": "it",
        "label": "IT ticket",
    }
    return (
        "That sounds like an IT issue. I can't run diagnostics from here, but I can raise an IT ticket with "
        "your description so the helpdesk follows up. Quick checks while you wait: restart the device, and "
        "confirm you are on the right network or VPN. Want me to raise the IT ticket?"
    )


DATA_HANDLERS: Dict[str, Any] = {
    "attendance": handle_attendance,
    "payroll": handle_payroll,
    "career": handle_career,
    "it_helpdesk": handle_it_helpdesk,
}
