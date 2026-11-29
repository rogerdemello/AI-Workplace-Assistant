"""Shared object-level visibility rules (who may see whose data)."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from ..models.user import User, UserRole


def _role(user: User) -> str:
    r = user.role
    return r.value if isinstance(r, UserRole) else str(r or "").lower()


def is_hr_or_admin(user: User) -> bool:
    return _role(user) in ("hr", "admin")


def is_direct_report(db: Session, viewer: User, target_id: UUID) -> bool:
    """True when ``target_id`` has ``viewer`` as their direct manager."""
    row = db.query(User.manager_id).filter(User.id == target_id).first()
    return bool(row and row[0] is not None and str(row[0]) == str(viewer.id))


def can_view_employee(db: Session, viewer: User, target_id: UUID) -> bool:
    """Self, HR/admin, or the target's direct manager."""
    if str(viewer.id) == str(target_id) or is_hr_or_admin(viewer):
        return True
    return _role(viewer) == "manager" and is_direct_report(db, viewer, target_id)
