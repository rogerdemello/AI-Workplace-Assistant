"""Directory: users for HR and profile lookup by id."""
from __future__ import annotations

from ...config import live_setting
import os
from datetime import date
from typing import List, Optional, Tuple
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func as sa_func, or_ as sa_or
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...auth import get_current_user, require_roles
from ...database import get_db
from ...models.department import Department
from ...models.survey import Survey, SurveyResponse
from ...models.ticket import Ticket
from ...models.user import User, UserRole, UserStatus
from ...models.leave_request import LeaveRequest, LeaveStatus as LeaveRowStatus, LeaveType
from ...models.sentiment_log import SentimentLog
from ...models.mood_entry import MoodEntry
from ...models.conversation import Message, MessageSender, Conversation
from datetime import datetime as _dt, timedelta as _td
import logging

logger = logging.getLogger(__name__)

# Single-word acks / fillers carry sentiment but no signal — keep them off
# the HR timeline so it reads as meaningful events, not noise.
_TRIVIAL_REPLIES = {
    "yeah", "yes", "yep", "y", "no", "nope", "n", "ok", "okay", "k",
    "sure", "thx", "thanks", "ty", "cool", "nice", "lol", "haha", "hmm",
}

router = APIRouter(prefix="/users", tags=["users"])


class UserListItem(BaseModel):
    id: str
    email: str
    name: str
    role: str
    employee_id: Optional[str] = None
    designation: Optional[str] = None
    department: str
    status: str

    model_config = ConfigDict(from_attributes=True)


class TimelineItem(BaseModel):
    date: str
    text: str
    tone: str


class UserDetailResponse(BaseModel):
    id: str
    email: str
    name: str
    role: str
    employee_id: Optional[str] = None
    designation: Optional[str] = None
    department: str
    location: str = "—"
    joined_at: Optional[str] = None
    manager_id: Optional[str] = None
    manager_name: Optional[str] = None
    sentiment: str = "neutral"
    risk_score: int = 0
    leave_balance: int = 0
    annual_leave_days: int = 25
    used_leave_days_ytd: int = 0

    model_config = ConfigDict(from_attributes=True)


def _dept_map(db: Session) -> dict[str, str]:
    return {str(d.id): d.name for d in db.query(Department).all()}


def _can_view(target: User, viewer: User) -> bool:
    if viewer.role in (UserRole.hr, UserRole.admin):
        return True
    return str(viewer.id) == str(target.id)


def _leave_balance_for_user(db: Session, user_id) -> Tuple[int, int, int]:
    annual = int(live_setting("ANNUAL_LEAVE_DAYS"))
    year_start = date(date.today().year, 1, 1)
    year_end = date(date.today().year, 12, 31)
    rows = (
        db.query(LeaveRequest)
        .filter(
            LeaveRequest.user_id == user_id,
            LeaveRequest.status == LeaveRowStatus.approved,
            # Only annual (paid) leave draws down the allowance; sick, WFH and
            # unpaid days do not.
            LeaveRequest.leave_type == LeaveType.paid,
            LeaveRequest.start_date <= year_end,
            LeaveRequest.end_date >= year_start,
        )
        .all()
    )
    used = 0
    for r in rows:
        s = max(r.start_date, year_start)
        e = min(r.end_date, year_end)
        if e >= s:
            used += (e - s).days + 1
    remaining = max(0, annual - used)
    return annual, used, remaining


def _role_value(user) -> str:
    return user.role.value if hasattr(user.role, "value") else str(user.role)


def _parse_optional_uuid(raw, field: str) -> Optional[UUID]:
    """'' / None -> None; anything else must be a UUID (422 otherwise, never a 500)."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    try:
        return UUID(str(raw).strip())
    except (ValueError, AttributeError):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field} must be a UUID")


def _validate_manager(db: Session, manager_id: Optional[UUID], subject_id: Optional[UUID]) -> None:
    if manager_id is None:
        return
    if subject_id is not None and manager_id == subject_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A user cannot manage themselves")
    mgr = db.query(User).filter(User.id == manager_id).first()
    if mgr is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="manager_id does not match a user")
    if subject_id is not None:
        # Reject reporting cycles: walk up from the proposed manager.
        seen = set()
        cur = mgr
        while cur is not None and cur.manager_id is not None and len(seen) < 100:
            if cur.manager_id == subject_id:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="That assignment would create a reporting cycle")
            if cur.manager_id in seen:
                break
            seen.add(cur.manager_id)
            cur = db.query(User).filter(User.id == cur.manager_id).first()


def _validate_department(db: Session, department_id: Optional[UUID]) -> None:
    if department_id is not None and db.query(Department).filter(Department.id == department_id).first() is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="department_id does not match a department")


def _email_taken(db: Session, email: str, exclude_id: Optional[UUID] = None) -> bool:
    q = db.query(User).filter(sa_func.lower(User.email) == email.lower())
    if exclude_id is not None:
        q = q.filter(User.id != exclude_id)
    return q.first() is not None


class UserSelfUpdate(BaseModel):
    name: Optional[str] = None
    designation: Optional[str] = None


class UserAdminUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    designation: Optional[str] = None
    department_id: Optional[str] = None
    manager_id: Optional[str] = None
    role: Optional[str] = None
    status: Optional[str] = None


class UserInvite(BaseModel):
    name: str
    email: str
    role: str = "employee"
    designation: Optional[str] = None
    department_id: Optional[str] = None
    manager_id: Optional[str] = None


class UserInviteResponse(UserListItem):
    # Returned once at creation so HR can hand the credential over out-of-band
    # when SMTP isn't wired. When an invite email is sent, the frontend can hide
    # the temp password and just confirm delivery.
    temp_password: str
    invite_email_sent: bool


@router.patch("/me", response_model=UserListItem)
def update_my_profile(
    payload: UserSelfUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Self-service profile edit (name, designation only)."""
    changed = False
    if payload.name is not None and payload.name.strip():
        current_user.name = payload.name.strip()
        changed = True
    if payload.designation is not None:
        current_user.designation = payload.designation.strip() or None
        changed = True

    if changed:
        db.add(current_user)
        db.commit()
        db.refresh(current_user)

    dept = _dept_map(db)
    dname = dept.get(str(current_user.department_id), "General") if current_user.department_id else "General"
    return UserListItem(
        id=str(current_user.id),
        email=current_user.email,
        name=current_user.name,
        role=current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role),
        employee_id=current_user.employee_id,
        designation=current_user.designation,
        department=dname,
        status=current_user.status.value if hasattr(current_user.status, "value") else str(current_user.status),
    )


@router.patch("/{user_id}", response_model=UserListItem)
def admin_update_user(
    user_id: UUID,
    payload: UserAdminUpdate,
    db: Session = Depends(get_db),
    _hr: User = Depends(require_roles(["hr", "admin"])),
):
    """Admin/HR: update any user. Role/status/department changes go through here."""
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if payload.role == "admin" and _role_value(_hr) != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only an admin can grant the admin role")
    if u.id == _hr.id and (
        (payload.role is not None and payload.role != _role_value(u))
        or (payload.status is not None and payload.status != "active")
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot change your own role or deactivate yourself")
    new_manager_id = _parse_optional_uuid(payload.manager_id, "manager_id")
    new_department_id = _parse_optional_uuid(payload.department_id, "department_id")
    if payload.manager_id is not None:
        _validate_manager(db, new_manager_id, u.id)
    if payload.department_id is not None:
        _validate_department(db, new_department_id)
    if payload.email is not None and payload.email.strip():
        new_email = payload.email.strip().lower()
        if "@" not in new_email:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A valid email is required")
        if _email_taken(db, new_email, exclude_id=u.id):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A user with that email already exists.")

    # Capture pre-update values so we can fire lifecycle check-ins on real
    # changes — manager re-assignment / role move are exactly the moments
    # continuous listening cares about.
    old_manager_id = u.manager_id
    old_designation = u.designation

    if payload.name is not None and payload.name.strip():
        u.name = payload.name.strip()
    if payload.email is not None and payload.email.strip():
        u.email = payload.email.strip().lower()
    if payload.designation is not None:
        u.designation = payload.designation.strip() or None
    if payload.department_id is not None:
        u.department_id = new_department_id
    if payload.manager_id is not None:
        u.manager_id = new_manager_id
    if payload.role is not None:
        try:
            u.role = UserRole(payload.role)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid role: {payload.role}")
    if payload.status is not None:
        try:
            u.status = UserStatus(payload.status)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid status: {payload.status}")

    db.add(u)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Update conflicts with an existing record")
    db.refresh(u)

    # Best-effort lifecycle check-ins — failures must not break the PATCH.
    try:
        from ...services.lifecycle_surveys import enqueue_lifecycle_check_in
        if u.manager_id != old_manager_id and u.manager_id is not None:
            enqueue_lifecycle_check_in(
                db,
                user_id=u.id,
                kind="manager_change",
                message_text="Heads up — your reporting line just changed. How's it been working with your new manager so far?",
            )
        if (u.designation or "") != (old_designation or "") and u.designation:
            enqueue_lifecycle_check_in(
                db,
                user_id=u.id,
                kind="role_change",
                message_text=f"You've moved into '{u.designation}'. How's the new role feeling so far?",
            )
    except Exception:
        logger.warning("Lifecycle check-in enqueue failed", exc_info=True)

    dept = _dept_map(db)
    dname = dept.get(str(u.department_id), "General") if u.department_id else "General"
    return UserListItem(
        id=str(u.id),
        email=u.email,
        name=u.name,
        role=u.role.value if hasattr(u.role, "value") else str(u.role),
        employee_id=u.employee_id,
        designation=u.designation,
        department=dname,
        status=u.status.value if hasattr(u.status, "value") else str(u.status),
    )


@router.post("", response_model=UserInviteResponse, status_code=status.HTTP_201_CREATED)
def invite_user(
    payload: UserInvite,
    db: Session = Depends(get_db),
    _hr: User = Depends(require_roles(["hr", "admin"])),
):
    """HR/admin: create (invite) a new user.

    Generates a temporary password and best-effort emails an invite when SMTP
    is configured. The temp password is also returned so HR can share it
    manually on deployments without outbound email.
    """
    import secrets
    from ...auth import hash_password

    email = (payload.email or "").strip().lower()
    name = (payload.name or "").strip()
    if not email or "@" not in email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A valid email is required.")
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Name is required.")
    if _email_taken(db, email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A user with that email already exists.")
    try:
        role = UserRole(payload.role)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid role: {payload.role}")
    if role == UserRole.admin and _role_value(_hr) != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only an admin can create admin users")
    invite_manager_id = _parse_optional_uuid(payload.manager_id, "manager_id")
    invite_department_id = _parse_optional_uuid(payload.department_id, "department_id")
    _validate_manager(db, invite_manager_id, None)
    _validate_department(db, invite_department_id)

    temp_password = secrets.token_urlsafe(9)
    user = User(
        name=name,
        email=email,
        hashed_password=hash_password(temp_password),
        role=role,
        designation=(payload.designation or "").strip() or None,
        department_id=invite_department_id,
        manager_id=invite_manager_id,
        status=UserStatus.active,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A user with that email already exists.")
    db.refresh(user)

    # Best-effort invite email — never fail the invite if SMTP is unset/broken.
    invite_email_sent = False
    try:
        from ...services.email_sender import send_email_via_smtp
        login_url = live_setting("FRONTEND_BASE_URL").rstrip("/") + "/login" if live_setting("FRONTEND_BASE_URL") else "the MARK app"
        send_email_via_smtp(
            to=email,
            subject="You've been invited to MARK",
            body=(
                f"Hi {name},\n\n"
                f"An account has been created for you on MARK.\n\n"
                f"Sign in at {login_url} with:\n"
                f"  Email: {email}\n"
                f"  Temporary password: {temp_password}\n\n"
                f"Please change your password after your first sign-in.\n"
            ),
        )
        invite_email_sent = True
    except Exception:
        logger.info("Invite email not sent (SMTP unconfigured or failed) for %s", email, exc_info=True)

    dept = _dept_map(db)
    dname = dept.get(str(user.department_id), "General") if user.department_id else "General"
    return UserInviteResponse(
        id=str(user.id),
        email=user.email,
        name=user.name,
        role=user.role.value if hasattr(user.role, "value") else str(user.role),
        employee_id=user.employee_id,
        designation=user.designation,
        department=dname,
        status=user.status.value if hasattr(user.status, "value") else str(user.status),
        temp_password=temp_password,
        invite_email_sent=invite_email_sent,
    )


@router.get("", response_model=List[UserListItem])
def list_users(
    status_filter: str = Query("active", alias="status", pattern="^(active|inactive|all)$"),
    q: Optional[str] = Query(None, max_length=100, description="Name/email contains"),
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _hr: User = Depends(require_roles(["hr", "admin"])),
):
    dept = _dept_map(db)
    query = db.query(User)
    if status_filter != "all":
        query = query.filter(User.status == UserStatus(status_filter))
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        query = query.filter(sa_or(sa_func.lower(User.name).like(like), sa_func.lower(User.email).like(like)))
    users = query.order_by(User.name).offset(offset).limit(limit).all()
    out: List[UserListItem] = []
    for u in users:
        dname = dept.get(str(u.department_id), "General") if u.department_id else "General"
        out.append(
            UserListItem(
                id=str(u.id),
                email=u.email,
                name=u.name,
                role=u.role.value if hasattr(u.role, "value") else str(u.role),
                employee_id=u.employee_id,
                designation=u.designation,
                department=dname,
                status=u.status.value if hasattr(u.status, "value") else str(u.status),
            )
        )
    return out


@router.get("/{user_id}/timeline", response_model=List[TimelineItem])
def get_user_timeline(
    user_id: UUID,
    limit: int = 12,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if not _can_view(u, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed")

    limit = max(1, min(limit, 40))
    # (timestamp, TimelineItem) so same-day events sort correctly by time, not
    # by insertion order or stringly-typed date.
    sortable: List[tuple[_dt, TimelineItem]] = []

    def _iso(d: _dt | None) -> str:
        return d.date().isoformat() if d else ""

    # Tickets — hide anonymous ones from the user's own timeline (the whole
    # point of an anonymous report is that it isn't attributable here).
    for t in (
        db.query(Ticket)
        .filter(Ticket.user_id == user_id, Ticket.is_anonymous.is_(False))
        .order_by(Ticket.created_at.desc())
        .limit(8)
        .all()
    ):
        sortable.append((
            t.created_at or _dt.min,
            TimelineItem(date=_iso(t.created_at), text=f"Ticket: {(t.query or '')[:80]}", tone="neutral"),
        ))

    for r in (
        db.query(SurveyResponse)
        .filter(SurveyResponse.user_id == user_id)
        .order_by(SurveyResponse.created_at.desc())
        .limit(5)
        .all()
    ):
        surv = db.query(Survey).filter(Survey.id == r.survey_id).first()
        title = surv.title if surv else "Survey"
        sortable.append((
            r.created_at or _dt.min,
            TimelineItem(date=_iso(r.created_at), text=f"Survey response: {title}", tone="positive"),
        ))

    for lv in (
        db.query(LeaveRequest)
        .filter(LeaveRequest.user_id == user_id)
        .order_by(LeaveRequest.created_at.desc())
        .limit(8)
        .all()
    ):
        st = lv.status.value if hasattr(lv.status, "value") else str(lv.status)
        lt = lv.leave_type.value if hasattr(lv.leave_type, "value") else str(lv.leave_type)
        lt_label = str(lt).replace("_", " ")
        if st == "approved":
            tone = "positive"
        elif st == "rejected":
            tone = "danger"
        else:
            tone = "neutral"
        sortable.append((
            lv.created_at or _dt.min,
            TimelineItem(
                date=_iso(lv.created_at),
                text=f"Leave ({st}): {lv.start_date} → {lv.end_date} ({lt_label})",
                tone=tone,
            ),
        ))

    # Chat-derived sentiment signals.
    # Pull more than 8 so we can drop dupes / "yeah" noise without coming up empty.
    sentiment_rows = (
        db.query(
            SentimentLog,
            Message.message_text,
            Message.conversation_id,
            Message.created_at.label("msg_at"),
        )
        .outerjoin(Message, Message.id == SentimentLog.message_id)
        .filter(SentimentLog.employee_id == user_id)
        .filter(SentimentLog.label.in_(("positive", "negative")))
        .order_by(SentimentLog.created_at.desc())
        .limit(24)
        .all()
    )

    # One query to find recent "Pulse check:" bot messages — used in Python to
    # tag sentiment items that follow a pulse question within ~60 minutes.
    pulse_cutoff = _dt.utcnow() - _td(days=30)
    pulse_by_conv: dict[str, List[_dt]] = {}
    for cid, cat in (
        db.query(Message.conversation_id, Message.created_at)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .filter(Conversation.user_id == user_id)
        .filter(Message.sender == MessageSender.bot)
        .filter(Message.message_text.contains("Pulse check:"))
        .filter(Message.created_at >= pulse_cutoff)
        .all()
    ):
        pulse_by_conv.setdefault(str(cid), []).append(cat)

    seen_msg_ids: set[str] = set()
    seen_norm_texts: set[str] = set()
    sentiment_added = 0
    for sl, msg_text, msg_conv_id, msg_at in sentiment_rows:
        if sentiment_added >= 8:
            break
        text_raw = (msg_text or "").strip()
        if not text_raw:
            continue
        norm = text_raw.lower().rstrip("!.?").strip()
        # Strip stray apostrophes/spaces so "what's a..." and "whats a..." collapse.
        norm_key = "".join(ch for ch in norm if ch.isalnum() or ch == " ").strip()
        norm_key = " ".join(norm_key.split())
        if norm in _TRIVIAL_REPLIES or len(norm) < 4:
            continue
        mkey = str(sl.message_id)
        if mkey in seen_msg_ids or norm_key in seen_norm_texts:
            continue
        seen_msg_ids.add(mkey)
        if norm_key:
            seen_norm_texts.add(norm_key)

        is_pulse_reply = False
        if msg_conv_id and msg_at:
            for pulse_at in pulse_by_conv.get(str(msg_conv_id), []):
                if pulse_at and pulse_at < msg_at and (msg_at - pulse_at).total_seconds() <= 3600:
                    is_pulse_reply = True
                    break

        emotion_raw = (sl.emotion or "").strip()
        if emotion_raw and emotion_raw != "neutral":
            descriptor = emotion_raw
        else:
            descriptor = "upbeat" if sl.label == "positive" else "down"

        snippet = text_raw.replace("\n", " ")
        if len(snippet) > 60:
            snippet = snippet[:60].rstrip() + "…"

        prefix = "Pulse reply" if is_pulse_reply else "Chat"
        sortable.append((
            sl.created_at or _dt.min,
            TimelineItem(
                date=_iso(sl.created_at),
                text=f"{prefix}: {descriptor} — “{snippet}”",
                tone="positive" if sl.label == "positive" else "danger",
            ),
        ))
        sentiment_added += 1

    # Mood check-ins (employee's own daily self-report). Skip bogus scores so
    # stale demo rows like "🙂 (4/100)" don't surface as danger.
    for me in (
        db.query(MoodEntry)
        .filter(MoodEntry.user_id == user_id)
        .order_by(MoodEntry.created_at.desc())
        .limit(5)
        .all()
    ):
        score = int(me.mood_score or 0)
        # Drop obviously-malformed scores (0, negative, >100, or on a 1–5 scale
        # rather than 0–100 — frontend mood chips use 80/55/35/15).
        if score < 10 or score > 100:
            continue
        emoji = me.mood_emoji.value if hasattr(me.mood_emoji, "value") else str(me.mood_emoji)
        if score >= 70:
            mtone = "positive"
        elif score <= 35:
            mtone = "danger"
        else:
            mtone = "neutral"
        sortable.append((
            me.created_at or _dt.min,
            TimelineItem(date=_iso(me.created_at), text=f"Mood check-in: {emoji} ({score}/100)", tone=mtone),
        ))

    sortable.sort(key=lambda kv: kv[0], reverse=True)
    return [item for _ts, item in sortable[:limit]]


@router.get("/{user_id}", response_model=UserDetailResponse)
def get_user_detail(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if not _can_view(u, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to view this profile")

    dept = _dept_map(db)
    dname = dept.get(str(u.department_id), "General") if u.department_id else "General"
    mgr_name = None
    if u.manager_id:
        m = db.query(User).filter(User.id == u.manager_id).first()
        if m:
            mgr_name = m.name

    from ...services.dashboard_analytics import employee_insights_for_hr

    risk = 0
    sentiment_label = "neutral"
    try:
        rows = employee_insights_for_hr(db, limit=1, user_ids=[u.id])
        match = next((r for r in rows if r.get("id") == str(u.id) or r.get("employee_id") == u.employee_id), None)
        if match:
            risk = int(match.get("risk_score") or 0)
            s = int(match.get("sentiment_score") or 50)
            if s >= 75:
                sentiment_label = "positive"
            elif s >= 55:
                sentiment_label = "neutral"
            elif s >= 35:
                sentiment_label = "watch"
            else:
                sentiment_label = "at_risk"
    except Exception:
        pass

    annual, used, remaining = _leave_balance_for_user(db, u.id)

    return UserDetailResponse(
        id=str(u.id),
        email=u.email,
        name=u.name,
        role=u.role.value if hasattr(u.role, "value") else str(u.role),
        employee_id=u.employee_id,
        designation=u.designation,
        department=dname,
        location="—",
        joined_at=u.created_at.date().isoformat() if u.created_at else None,
        manager_id=str(u.manager_id) if u.manager_id else None,
        manager_name=mgr_name,
        sentiment=sentiment_label,
        risk_score=risk,
        leave_balance=remaining,
        annual_leave_days=annual,
        used_leave_days_ytd=used,
    )
