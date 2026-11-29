"""Data Assist: employee self-service attendance, payslips, holidays and career data,
plus HR bulk import. Paths are mounted under /api/v1.

Visibility rules:
  * ``/me/*`` always resolves to the caller; no employee id is accepted.
  * Payslips are strictly own-only. HR/admin may list an employee's payslips for
    import verification; managers never see payslips.
  * Attendance of another employee uses ``can_view_employee`` (self, HR/admin, direct manager).
  * Import endpoints are HR/admin only, validated row by row, and audited.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...auth import get_current_user, require_roles
from ...auth.scope import can_view_employee
from ...database import get_db
from ...models.audit_log import AuditLog
from ...models.data_assist import (
    AttendanceRecord,
    CareerLevel,
    CompanyHoliday,
    EmployeeSkill,
    LearningCourse,
    Payslip,
)
from ...models.user import User
from ...services import data_assist as svc

logger = logging.getLogger(__name__)

router = APIRouter(tags=["data-assist"])

MAX_BODY_BYTES = 5 * 1024 * 1024


def _bad(exc: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


def _month_or_422(month: Optional[str]):
    try:
        return svc.month_bounds(month)
    except svc.DataAssistError as exc:
        raise _bad(exc)


# --------------------------------------------------------------------------- attendance
def _attendance_payload(db: Session, user: User, month: Optional[str]) -> Dict[str, Any]:
    first, last = _month_or_422(month)
    recs = svc.get_attendance(db, user.id, first, last)
    return {
        "employee_id": str(user.id),
        "month": first.strftime("%Y-%m"),
        "has_data": bool(recs),
        "records": [svc.attendance_record_dict(r) for r in recs],
    }


@router.get("/me/attendance")
def my_attendance(
    month: Optional[str] = Query(None, description="YYYY-MM, default current month"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _attendance_payload(db, current_user, month)


@router.get("/me/attendance/summary")
def my_attendance_summary(
    month: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    first, last = _month_or_422(month)
    return {"employee_id": str(current_user.id), **svc.attendance_summary(db, current_user.id, first, last)}


def _scoped_employee(db: Session, viewer: User, employee_id: UUID) -> User:
    target = db.query(User).filter(User.id == employee_id).first()
    # Same 404 for "missing" and "not yours" so ids cannot be probed.
    if target is None or not can_view_employee(db, viewer, employee_id):
        raise HTTPException(status_code=404, detail="Employee not found")
    return target


@router.get("/data-assist/employees/{employee_id}/attendance")
def employee_attendance(
    employee_id: UUID,
    month: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _attendance_payload(db, _scoped_employee(db, current_user, employee_id), month)


@router.get("/data-assist/employees/{employee_id}/attendance/summary")
def employee_attendance_summary(
    employee_id: UUID,
    month: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    target = _scoped_employee(db, current_user, employee_id)
    first, last = _month_or_422(month)
    return {"employee_id": str(target.id), **svc.attendance_summary(db, target.id, first, last)}


# --------------------------------------------------------------------------- payslips
@router.get("/me/payslips")
def my_payslips(
    limit: int = Query(24, ge=1, le=60),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = svc.own_payslips(db, current_user.id, limit)
    return {"has_data": bool(rows), "payslips": [svc.payslip_dict(p, detail=False) for p in rows]}


@router.get("/me/payslips/{payslip_id}")
def my_payslip(
    payslip_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    p = svc.own_payslip(db, current_user.id, payslip_id)
    if p is None:  # also covers other people's payslips: identical response
        raise HTTPException(status_code=404, detail="Payslip not found")
    return svc.payslip_dict(p)


@router.get("/data-assist/employees/{employee_id}/payslips")
def employee_payslips_for_hr(
    employee_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["hr", "admin"])),
):
    """HR/admin only (to verify an import). Includes drafts."""
    rows = (
        db.query(Payslip).filter(Payslip.user_id == employee_id).order_by(Payslip.pay_month.desc()).limit(60).all()
    )
    return {"employee_id": str(employee_id), "payslips": [svc.payslip_dict(p) for p in rows]}


# --------------------------------------------------------------------------- holidays
@router.get("/holidays")
def holidays(
    year: Optional[int] = Query(None, ge=2000, le=2100),
    region: Optional[str] = Query(None, max_length=32, description="e.g. IN; ALL-region holidays are always included"),
    upcoming: bool = Query(False, description="Only holidays from today onwards"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from datetime import date

    rows = svc.list_holidays(db, year, region)
    if upcoming:
        rows = [h for h in rows if h.holiday_date >= date.today()]
    nxt = svc.next_holiday(db, region=region)
    return {
        "has_data": bool(rows),
        "year": year,
        "region": region,
        "next": svc.holiday_dict(nxt) if nxt else None,
        "holidays": [svc.holiday_dict(h) for h in rows],
    }


# --------------------------------------------------------------------------- career
@router.get("/me/career")
def my_career(
    target: Optional[str] = Query(None, max_length=150, description="Target role title; default is the next level"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return svc.career_report(db, current_user, target)


class SkillIn(BaseModel):
    skill: str = Field(min_length=1, max_length=100)
    proficiency: int = Field(ge=1, le=5)


@router.get("/me/skills")
def my_skills(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = db.query(EmployeeSkill).filter(EmployeeSkill.user_id == current_user.id).order_by(EmployeeSkill.skill).all()
    return {"skills": [{"skill": r.skill, "proficiency": r.proficiency} for r in rows]}


@router.post("/me/skills")
def set_my_skill(body: SkillIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        row = svc.set_own_skill(db, current_user.id, body.skill, body.proficiency)
    except svc.DataAssistError as exc:
        raise _bad(exc)
    return {"skill": row.skill, "proficiency": row.proficiency}


@router.get("/career/levels")
def career_levels(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = db.query(CareerLevel).order_by(CareerLevel.track, CareerLevel.rank).all()
    return {
        "has_data": bool(rows),
        "levels": [
            {"track": r.track, "title": r.title, "rank": r.rank, "description": r.description,
             "required_skills": r.required_skills or []}
            for r in rows
        ],
    }


# --------------------------------------------------------------------------- import (HR)
async def _read_rows(request: Request) -> List[Dict[str, Any]]:
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Payload too large (max 5 MB)")
    ctype = (request.headers.get("content-type") or "").lower()
    text = raw.decode("utf-8-sig", errors="replace")
    try:
        if "csv" in ctype or "text/plain" in ctype:
            return svc.parse_csv(text)
        data = json.loads(text)
    except svc.DataAssistError as exc:
        raise _bad(exc)
    except ValueError:
        raise HTTPException(status_code=422, detail="Body must be JSON ({\"rows\": [...]}) or CSV (Content-Type: text/csv)")
    rows = data.get("rows") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise HTTPException(status_code=422, detail="Expected {\"rows\": [...]} or a JSON array")
    return rows


def _audit(db: Session, request: Request, actor: User, kind: str, body_sha: str, status: int, result: Dict[str, Any]) -> None:
    try:
        db.add(
            AuditLog(
                actor_id=actor.id,
                method="POST",
                path=f"/api/v1/data-assist/import/{kind}"[:500],
                target_type=f"data_assist_import_{kind}"[:64],
                # No row content (payroll PII) is stored: only outcome counts in target_id.
                target_id=f"c{result.get('created', 0)}u{result.get('updated', 0)}e{len(result.get('errors', []))}"[:64],
                payload_sha256=body_sha,
                status_code=status,
                ip=(request.client.host if request.client else None),
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("data-assist import audit failed")


@router.post("/data-assist/import/{kind}")
async def import_data(
    kind: str,
    request: Request,
    strict: bool = Query(False, description="Write nothing if any row is invalid"),
    dry_run: bool = Query(False, description="Validate only"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["hr", "admin"])),
):
    """Bulk upsert. Body: JSON ``{"rows": [...]}`` or CSV (``Content-Type: text/csv``).

    kind = attendance | payslips | holidays | career. Idempotent: rows upsert on
    (employee, date) / (employee, month) / (date, region, name) / (track, title) etc.
    """
    if kind not in svc.IMPORT_KINDS:
        raise HTTPException(status_code=404, detail=f"Unknown import kind. Use one of: {', '.join(svc.IMPORT_KINDS)}")
    rows = await _read_rows(request)
    body_sha = hashlib.sha256(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()
    try:
        result = svc.import_rows(db, kind, rows, strict=strict, dry_run=dry_run)
    except svc.DataAssistError as exc:
        _audit(db, request, current_user, kind, body_sha, 422, {})
        raise _bad(exc)
    if not dry_run:
        _audit(db, request, current_user, kind, body_sha, 200, result)
    return result


@router.get("/data-assist/status")
def data_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["hr", "admin"])),
):
    """Row counts so HR can see what has been loaded."""
    return {
        "attendance_records": db.query(AttendanceRecord).count(),
        "payslips": db.query(Payslip).count(),
        "holidays": db.query(CompanyHoliday).count(),
        "career_levels": db.query(CareerLevel).count(),
        "courses": db.query(LearningCourse).count(),
        "employee_skills": db.query(EmployeeSkill).count(),
    }
