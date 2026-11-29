"""Data Assist service: read models + validated bulk import for HR data.

Pure functions over a SQLAlchemy session so the REST layer and the chat advisors share
one source of truth. Nothing here fabricates data: empty tables yield empty results and
callers report "no data yet".
"""

from __future__ import annotations

import csv
import io
import json
import re
from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models.data_assist import (
    ATTENDANCE_STATUSES,
    PAYSLIP_STATUSES,
    AttendanceRecord,
    CareerLevel,
    CompanyHoliday,
    EmployeeSkill,
    LearningCourse,
    Payslip,
)
from ..models.user import User

MAX_IMPORT_ROWS = 5000
IMPORT_KINDS = ("attendance", "payslips", "holidays", "career")
_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")


class DataAssistError(ValueError):
    """Raised for caller mistakes (bad month, bad payload)."""


# --------------------------------------------------------------------------- dates
def month_bounds(month: Optional[str], today: Optional[date] = None) -> Tuple[date, date]:
    """``YYYY-MM`` (default: current month) -> (first_day, last_day)."""
    if not month:
        t = today or date.today()
        y, m = t.year, t.month
    else:
        mt = _MONTH_RE.match(month.strip())
        if not mt:
            raise DataAssistError("month must be in YYYY-MM format")
        y, m = int(mt.group(1)), int(mt.group(2))
        if not 1 <= m <= 12 or not 2000 <= y <= 2100:
            raise DataAssistError("month is out of range")
    return date(y, m, 1), date(y, m, monthrange(y, m)[1])


def _weekdays(first: date, last: date) -> int:
    d, n = first, 0
    while d <= last:
        if d.weekday() < 5:
            n += 1
        d += timedelta(days=1)
    return n


# --------------------------------------------------------------------------- attendance
def attendance_record_dict(r: AttendanceRecord) -> Dict[str, Any]:
    return {
        "date": r.work_date.isoformat(),
        "status": r.status,
        "check_in": r.check_in.isoformat() if r.check_in else None,
        "check_out": r.check_out.isoformat() if r.check_out else None,
        "hours": r.hours,
    }


def get_attendance(db: Session, user_id: UUID, first: date, last: date) -> List[AttendanceRecord]:
    return (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.user_id == user_id,
            AttendanceRecord.work_date >= first,
            AttendanceRecord.work_date <= last,
        )
        .order_by(AttendanceRecord.work_date)
        .all()
    )


def attendance_summary(db: Session, user_id: UUID, first: date, last: date) -> Dict[str, Any]:
    recs = get_attendance(db, user_id, first, last)
    counts = {s: 0 for s in ATTENDANCE_STATUSES}
    hours: List[float] = []
    for r in recs:
        counts[r.status] = counts.get(r.status, 0) + 1
        if r.status in ("present", "wfh", "half_day") and r.hours is not None:
            hours.append(float(r.hours))
    holiday_dates = {
        h[0]
        for h in db.query(CompanyHoliday.holiday_date)
        .filter(CompanyHoliday.holiday_date >= first, CompanyHoliday.holiday_date <= last)
        .all()
    }
    weekday_holidays = sum(1 for d in holiday_dates if d.weekday() < 5)
    days_worked = counts["present"] + counts["wfh"] + 0.5 * counts["half_day"]
    return {
        "month": first.strftime("%Y-%m"),
        "has_data": bool(recs),
        "records": len(recs),
        "days_worked": days_worked,
        "present": counts["present"],
        "wfh": counts["wfh"],
        "half_day": counts["half_day"],
        "absent": counts["absent"],
        "leave": counts["leave"],
        "holiday": counts["holiday"],
        "total_hours": round(sum(hours), 2),
        "avg_hours": round(sum(hours) / len(hours), 2) if hours else None,
        "working_days_in_month": max(0, _weekdays(first, last) - weekday_holidays),
    }


# --------------------------------------------------------------------------- payslips
def _num(v: Any) -> float:
    return float(v) if v is not None else 0.0


def payslip_dict(p: Payslip, detail: bool = True) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "id": str(p.id),
        "month": p.pay_month.strftime("%Y-%m"),
        "gross": _num(p.gross),
        "total_deductions": _num(p.total_deductions),
        "net": _num(p.net),
        "currency": p.currency,
        "status": p.status,
    }
    if detail:
        out["deductions"] = [
            {"name": k, "amount": _num(v)} for k, v in (p.deductions or {}).items()
        ]
    return out


def own_payslips(db: Session, user_id: UUID, limit: int = 24) -> List[Payslip]:
    """Published payslips for exactly this user, newest first."""
    return (
        db.query(Payslip)
        .filter(Payslip.user_id == user_id, Payslip.status == "published")
        .order_by(Payslip.pay_month.desc())
        .limit(limit)
        .all()
    )


def own_payslip(db: Session, user_id: UUID, payslip_id: UUID) -> Optional[Payslip]:
    return (
        db.query(Payslip)
        .filter(Payslip.id == payslip_id, Payslip.user_id == user_id, Payslip.status == "published")
        .first()
    )


# --------------------------------------------------------------------------- holidays
def holiday_dict(h: CompanyHoliday) -> Dict[str, Any]:
    return {
        "id": str(h.id),
        "date": h.holiday_date.isoformat(),
        "name": h.name,
        "region": h.region,
        "optional": bool(h.is_optional),
        "weekday": h.holiday_date.strftime("%A"),
    }


def list_holidays(db: Session, year: Optional[int] = None, region: Optional[str] = None) -> List[CompanyHoliday]:
    q = db.query(CompanyHoliday)
    if year:
        q = q.filter(CompanyHoliday.holiday_date >= date(year, 1, 1), CompanyHoliday.holiday_date <= date(year, 12, 31))
    if region:
        q = q.filter(func.upper(CompanyHoliday.region).in_([region.upper(), "ALL"]))
    return q.order_by(CompanyHoliday.holiday_date, CompanyHoliday.name).all()


def next_holiday(db: Session, today: Optional[date] = None, region: Optional[str] = None) -> Optional[CompanyHoliday]:
    q = db.query(CompanyHoliday).filter(CompanyHoliday.holiday_date >= (today or date.today()))
    if region:
        q = q.filter(func.upper(CompanyHoliday.region).in_([region.upper(), "ALL"]))
    return q.order_by(CompanyHoliday.holiday_date, CompanyHoliday.name).first()


# --------------------------------------------------------------------------- career
def _norm_skill(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip()).lower()


def find_level(db: Session, text: str) -> Optional[CareerLevel]:
    """Longest career-level title that appears in ``text`` (case-insensitive)."""
    low = (text or "").lower()
    best: Optional[CareerLevel] = None
    for lv in db.query(CareerLevel).all():
        t = lv.title.lower()
        if t in low and (best is None or len(t) > len(best.title)):
            best = lv
    return best


def _level_brief(lv: Optional[CareerLevel]) -> Optional[Dict[str, Any]]:
    return {"track": lv.track, "title": lv.title, "rank": lv.rank, "description": lv.description} if lv else None


def course_dict(c: LearningCourse) -> Dict[str, Any]:
    return {
        "id": str(c.id), "title": c.title, "skill": c.skill, "level": c.level,
        "provider": c.provider, "url": c.url, "duration_hours": c.duration_hours,
    }


def career_report(db: Session, user: User, target: Optional[str] = None) -> Dict[str, Any]:
    """Skills gap towards ``target`` (title, or the next level on the current track)."""
    levels = db.query(CareerLevel).order_by(CareerLevel.track, CareerLevel.rank).all()
    mine = {
        _norm_skill(s.skill): (s.skill, int(s.proficiency))
        for s in db.query(EmployeeSkill).filter(EmployeeSkill.user_id == user.id).all()
    }
    designation = (user.designation or "").strip().lower()
    current = next((lv for lv in levels if lv.title.lower() == designation), None)

    target_level: Optional[CareerLevel] = None
    if target:
        t = target.strip().lower()
        target_level = next((lv for lv in levels if lv.title.lower() == t), None) or next(
            (lv for lv in levels if t in lv.title.lower()), None
        )
    inferred = False
    if not target:
        if not current and levels and mine:
            # Designation doesn't name a career level ("Team Member"): place the employee by their
            # skills — the highest level whose required skills they already meet — so a gap can show.
            def _meets(lv: CareerLevel) -> bool:
                reqs = [r for r in (lv.required_skills or []) if str(r.get("skill", "")).strip()]
                return bool(reqs) and all(
                    mine.get(_norm_skill(str(r["skill"])), ("", 0))[1] >= int(r.get("level", 1) or 1) for r in reqs
                )

            met = [lv for lv in levels if _meets(lv)]
            if met:
                current = max(met, key=lambda lv: lv.rank)
            else:
                first = min(levels, key=lambda lv: lv.rank)
                target_level = first
            inferred = True
        if current and not target_level:
            nxt = [lv for lv in levels if lv.track == current.track and lv.rank > current.rank]
            target_level = nxt[0] if nxt else None

    report: Dict[str, Any] = {
        "has_data": bool(levels),
        "current_level": _level_brief(current),
        "current_level_inferred": inferred,
        "target_level": _level_brief(target_level),
        "my_skills": [{"skill": n, "proficiency": p} for n, p in sorted(mine.values())],
        "skills_gap": [],
        "skills_met": [],
        "suggested_courses": [],
    }
    if not target_level:
        return report

    gap_skills: List[Tuple[str, int]] = []
    for req in target_level.required_skills or []:
        name, need = str(req.get("skill", "")).strip(), int(req.get("level", 1) or 1)
        if not name:
            continue
        have = mine.get(_norm_skill(name), (name, 0))[1]
        row = {"skill": name, "required": need, "current": have}
        if have < need:
            report["skills_gap"].append({**row, "gap": need - have})
            gap_skills.append((name, have))
        else:
            report["skills_met"].append(row)

    seen = set()
    for name, have in gap_skills:
        courses = (
            db.query(LearningCourse)
            .filter(func.lower(LearningCourse.skill) == name.lower(), LearningCourse.level > have)
            .order_by(LearningCourse.level)
            .all()
        )
        for c in courses:
            if c.id in seen:
                continue
            seen.add(c.id)
            report["suggested_courses"].append(course_dict(c))
    return report


def set_own_skill(db: Session, user_id: UUID, skill: str, proficiency: int) -> EmployeeSkill:
    skill = re.sub(r"\s+", " ", skill.strip())
    if not skill or len(skill) > 100:
        raise DataAssistError("skill must be 1-100 characters")
    if not 1 <= int(proficiency) <= 5:
        raise DataAssistError("proficiency must be between 1 and 5")
    row = (
        db.query(EmployeeSkill)
        .filter(EmployeeSkill.user_id == user_id, func.lower(EmployeeSkill.skill) == skill.lower())
        .first()
    )
    if row:
        row.proficiency = int(proficiency)
    else:
        row = EmployeeSkill(user_id=user_id, skill=skill, proficiency=int(proficiency))
        db.add(row)
    db.commit()
    return row


# --------------------------------------------------------------------------- import
def parse_csv(text: str) -> List[Dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if not reader.fieldnames:
        raise DataAssistError("CSV has no header row")
    return [dict(r) for r in reader]


def _clean(row: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in row.items():
        if k is None:
            continue
        key = str(k).strip().lower()
        if isinstance(v, str):
            v = v.strip()
            if v == "":
                v = None
        out[key] = v
    return out


def _employee(db: Session, row: Dict[str, Any], cache: Dict[str, Optional[User]]) -> User:
    email = row.get("employee_email") or row.get("email") or ""
    code = row.get("employee_id") or row.get("employee_code")
    if not email and not code:
        raise ValueError("employee_email or employee_id is required")
    key = f"e:{str(email).lower()}" if email else f"c:{code}"
    if key not in cache:
        q = db.query(User)
        cache[key] = (
            q.filter(func.lower(User.email) == str(email).lower()).first()
            if email else q.filter(User.employee_id == str(code)).first()
        )
    user = cache[key]
    if user is None:
        raise ValueError(f"unknown employee {email or code}")
    return user


def _date(v: Any, field: str) -> date:
    if isinstance(v, date) and not isinstance(v, datetime):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be an ISO date (YYYY-MM-DD)")


def _dt(v: Any, on: date, field: str) -> Optional[datetime]:
    if v is None:
        return None
    s = str(v).strip()
    try:
        if re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", s):
            hh, mm = s.split(":")[:2]
            return datetime(on.year, on.month, on.day, int(hh), int(mm))
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d.replace(tzinfo=None) if d.tzinfo else d
    except ValueError:
        raise ValueError(f"{field} must be HH:MM or an ISO datetime")


def _money(v: Any, field: str) -> Decimal:
    try:
        d = Decimal(str(v).replace(",", ""))
    except (InvalidOperation, TypeError):
        raise ValueError(f"{field} must be a number")
    if not d.is_finite() or d < 0 or d > Decimal("1000000000"):
        raise ValueError(f"{field} is out of range")
    return d.quantize(Decimal("0.01"))


def _bool(v: Any) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "y")


def _apply_attendance(db: Session, row: Dict[str, Any], cache: Dict) -> str:
    user = _employee(db, row, cache)
    d = _date(row.get("date"), "date")
    if abs((d - date.today()).days) > 366 * 5:
        raise ValueError("date is implausibly far from today")
    cin, cout = _dt(row.get("check_in"), d, "check_in"), _dt(row.get("check_out"), d, "check_out")
    status = str(row.get("status") or ("present" if cin else "")).lower()
    if status not in ATTENDANCE_STATUSES:
        raise ValueError(f"status must be one of {', '.join(ATTENDANCE_STATUSES)}")
    if cin and cout and cout <= cin:
        raise ValueError("check_out must be after check_in")
    hours = row.get("hours")
    if hours is not None:
        try:
            hours = float(hours)
        except (TypeError, ValueError):
            raise ValueError("hours must be a number")
        if not 0 <= hours <= 24:
            raise ValueError("hours must be between 0 and 24")
    elif cin and cout:
        hours = round((cout - cin).total_seconds() / 3600, 2)
    existing = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.user_id == user.id, AttendanceRecord.work_date == d)
        .first()
    )
    if existing:
        existing.status, existing.check_in, existing.check_out, existing.hours = status, cin, cout, hours
        existing.source = "import"
        return "updated"
    db.add(AttendanceRecord(user_id=user.id, work_date=d, status=status, check_in=cin,
                            check_out=cout, hours=hours, source="import"))
    return "created"


def _deductions(row: Dict[str, Any]) -> Dict[str, float]:
    ded: Dict[str, Decimal] = {}
    raw = row.get("deductions")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raise ValueError("deductions must be a JSON object")
    if raw is not None:
        if not isinstance(raw, dict):
            raise ValueError("deductions must be an object of name -> amount")
        for k, v in raw.items():
            ded[str(k).strip()[:80]] = _money(v, f"deduction {k}")
    for k, v in row.items():  # CSV: deduction_<name> columns
        if k.startswith("deduction_") and v is not None:
            name = k[len("deduction_"):].replace("_", " ").strip().title()
            ded[name] = _money(v, k)
    return {k: float(v) for k, v in ded.items()}


def _apply_payslip(db: Session, row: Dict[str, Any], cache: Dict) -> str:
    user = _employee(db, row, cache)
    if not row.get("month"):
        raise ValueError("month (YYYY-MM) is required")
    try:
        first, _ = month_bounds(str(row["month"]))
    except DataAssistError as exc:
        raise ValueError(str(exc))
    gross = _money(row.get("gross"), "gross")
    ded = _deductions(row)
    total = sum((Decimal(str(v)) for v in ded.values()), Decimal("0")).quantize(Decimal("0.01"))
    net = _money(row["net"], "net") if row.get("net") is not None else gross - total
    if abs((gross - total) - net) > Decimal("0.01"):
        raise ValueError("net must equal gross minus total deductions")
    if net < 0:
        raise ValueError("deductions exceed gross")
    currency = str(row.get("currency") or "INR").upper()
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("currency must be a 3-letter code")
    status = str(row.get("status") or "published").lower()
    if status not in PAYSLIP_STATUSES:
        raise ValueError(f"status must be one of {', '.join(PAYSLIP_STATUSES)}")
    existing = db.query(Payslip).filter(Payslip.user_id == user.id, Payslip.pay_month == first).first()
    vals = dict(gross=gross, deductions=ded, total_deductions=total, net=net, currency=currency, status=status)
    if existing:
        for k, v in vals.items():
            setattr(existing, k, v)
        return "updated"
    db.add(Payslip(user_id=user.id, pay_month=first, **vals))
    return "created"


def _apply_holiday(db: Session, row: Dict[str, Any], cache: Dict) -> str:
    d = _date(row.get("date"), "date")
    name = str(row.get("name") or "").strip()
    if not name or len(name) > 200:
        raise ValueError("name is required (max 200 chars)")
    region = str(row.get("region") or "ALL").strip().upper()[:32]
    optional = _bool(row.get("optional") or row.get("is_optional") or False)
    existing = (
        db.query(CompanyHoliday)
        .filter(CompanyHoliday.holiday_date == d, CompanyHoliday.region == region, CompanyHoliday.name == name)
        .first()
    )
    if existing:
        existing.is_optional = optional
        return "updated"
    db.add(CompanyHoliday(holiday_date=d, name=name, region=region, is_optional=optional))
    return "created"


def _required_skills(raw: Any) -> List[Dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, str):
        s = raw.strip()
        if s.startswith("["):
            try:
                raw = json.loads(s)
            except ValueError:
                raise ValueError("required_skills must be valid JSON or 'Skill:level;Skill:level'")
        else:
            raw = []
            for part in s.split(";"):
                if not part.strip():
                    continue
                name, _, lvl = part.partition(":")
                raw.append({"skill": name.strip(), "level": lvl.strip() or 1})
    if not isinstance(raw, list):
        raise ValueError("required_skills must be a list")
    out = []
    for item in raw:
        if not isinstance(item, dict) or not str(item.get("skill", "")).strip():
            raise ValueError("each required skill needs a 'skill' name")
        try:
            lvl = int(item.get("level", 1))
        except (TypeError, ValueError):
            raise ValueError("skill level must be an integer 1-5")
        if not 1 <= lvl <= 5:
            raise ValueError("skill level must be between 1 and 5")
        out.append({"skill": str(item["skill"]).strip()[:100], "level": lvl})
    return out


def _apply_career(db: Session, row: Dict[str, Any], cache: Dict) -> str:
    kind = str(row.get("kind") or "").lower()
    if kind == "level":
        track, title = str(row.get("track") or "").strip(), str(row.get("title") or "").strip()
        if not track or not title:
            raise ValueError("level rows need track and title")
        try:
            rank = int(row.get("rank") or 1)
        except ValueError:
            raise ValueError("rank must be an integer")
        skills = _required_skills(row.get("required_skills"))
        existing = db.query(CareerLevel).filter(CareerLevel.track == track, CareerLevel.title == title).first()
        if existing:
            existing.rank, existing.required_skills = rank, skills
            existing.description = row.get("description")
            return "updated"
        db.add(CareerLevel(track=track[:100], title=title[:150], rank=rank,
                           description=row.get("description"), required_skills=skills))
        return "created"
    if kind == "course":
        title, skill = str(row.get("title") or "").strip(), str(row.get("skill") or "").strip()
        if not title or not skill:
            raise ValueError("course rows need title and skill")
        try:
            level = int(row.get("level") or 1)
            hours = float(row["duration_hours"]) if row.get("duration_hours") is not None else None
        except ValueError:
            raise ValueError("level must be an integer and duration_hours a number")
        if not 1 <= level <= 5:
            raise ValueError("level must be between 1 and 5")
        existing = db.query(LearningCourse).filter(LearningCourse.title == title, LearningCourse.skill == skill).first()
        if existing:
            existing.level, existing.provider, existing.url, existing.duration_hours = (
                level, row.get("provider"), row.get("url"), hours)
            return "updated"
        db.add(LearningCourse(title=title[:200], skill=skill[:100], level=level, provider=row.get("provider"),
                              url=row.get("url"), duration_hours=hours))
        return "created"
    if kind == "skill":
        user = _employee(db, row, cache)
        skill = str(row.get("skill") or "").strip()
        try:
            prof = int(row.get("proficiency") or 0)
        except ValueError:
            raise ValueError("proficiency must be an integer 1-5")
        if not skill or not 1 <= prof <= 5:
            raise ValueError("skill rows need skill and proficiency 1-5")
        existing = db.query(EmployeeSkill).filter(
            EmployeeSkill.user_id == user.id, func.lower(EmployeeSkill.skill) == skill.lower()).first()
        if existing:
            existing.proficiency = prof
            return "updated"
        db.add(EmployeeSkill(user_id=user.id, skill=skill[:100], proficiency=prof))
        return "created"
    raise ValueError("kind must be one of level, course, skill")


_APPLIERS = {
    "attendance": _apply_attendance,
    "payslips": _apply_payslip,
    "holidays": _apply_holiday,
    "career": _apply_career,
}


def import_rows(
    db: Session, kind: str, rows: Iterable[Dict[str, Any]], *, strict: bool = False, dry_run: bool = False
) -> Dict[str, Any]:
    """Validate and upsert ``rows``. Per-row errors are reported, never raised.

    ``strict``: if any row is invalid nothing is written. ``dry_run``: validate only.
    """
    applier = _APPLIERS[kind]
    rows = list(rows)
    if not rows:
        raise DataAssistError("no rows supplied")
    if len(rows) > MAX_IMPORT_ROWS:
        raise DataAssistError(f"too many rows (max {MAX_IMPORT_ROWS})")
    cache: Dict[str, Optional[User]] = {}
    created = updated = 0
    errors: List[Dict[str, Any]] = []
    for i, raw in enumerate(rows, start=1):
        if not isinstance(raw, dict):
            errors.append({"row": i, "error": "row must be an object"})
            continue
        try:
            outcome = applier(db, _clean(raw), cache)  # validates fully before mutating
        except ValueError as exc:
            errors.append({"row": i, "error": str(exc)})
            continue
        created += outcome == "created"
        updated += outcome == "updated"
    applied = not dry_run and not (strict and errors)
    if applied:
        db.commit()
    else:
        db.rollback()
    return {
        "kind": kind,
        "received": len(rows),
        "created": created if applied else 0,
        "updated": updated if applied else 0,
        "valid": created + updated,
        "errors": errors,
        "applied": applied,
        "dry_run": dry_run,
    }
