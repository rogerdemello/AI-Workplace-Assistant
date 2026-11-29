"""Minimal departments API (list for everyone signed in; manage for HR/admin)."""
from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ...auth import get_current_user, require_roles
from ...database import get_db
from ...models.department import Department
from ...models.user import User

router = APIRouter(prefix="/departments", tags=["departments"])


class DepartmentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=255)


class DepartmentUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=255)


class DepartmentResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str] = None
    member_count: int = 0

    model_config = ConfigDict(from_attributes=True)


def _name_taken(db: Session, name: str, exclude: Optional[UUID] = None) -> bool:
    q = db.query(Department).filter(func.lower(Department.name) == name.strip().lower())
    if exclude is not None:
        q = q.filter(Department.id != exclude)
    return q.first() is not None


def _to_response(db: Session, d: Department) -> DepartmentResponse:
    count = db.query(func.count(User.id)).filter(User.department_id == d.id).scalar() or 0
    return DepartmentResponse(id=d.id, name=d.name, description=d.description, member_count=int(count))


@router.get("", response_model=List[DepartmentResponse])
def list_departments(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    return [_to_response(db, d) for d in db.query(Department).order_by(Department.name).all()]


@router.post("", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    db: Session = Depends(get_db),
    _hr: User = Depends(require_roles(["hr", "admin"])),
):
    if _name_taken(db, payload.name):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A department with that name already exists")
    d = Department(name=payload.name.strip(), description=(payload.description or "").strip() or None)
    db.add(d)
    db.commit()
    db.refresh(d)
    return _to_response(db, d)


@router.patch("/{department_id}", response_model=DepartmentResponse)
def update_department(
    department_id: UUID,
    payload: DepartmentUpdate,
    db: Session = Depends(get_db),
    _hr: User = Depends(require_roles(["hr", "admin"])),
):
    d = db.query(Department).filter(Department.id == department_id).first()
    if d is None:
        raise HTTPException(status_code=404, detail="Department not found")
    if payload.name is not None:
        if _name_taken(db, payload.name, exclude=d.id):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A department with that name already exists")
        d.name = payload.name.strip()
    if payload.description is not None:
        d.description = payload.description.strip() or None
    db.commit()
    db.refresh(d)
    return _to_response(db, d)


@router.delete("/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_department(
    department_id: UUID,
    db: Session = Depends(get_db),
    _hr: User = Depends(require_roles(["hr", "admin"])),
):
    d = db.query(Department).filter(Department.id == department_id).first()
    if d is None:
        raise HTTPException(status_code=404, detail="Department not found")
    if db.query(func.count(User.id)).filter(User.department_id == d.id).scalar():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Department still has members; reassign them first")
    db.delete(d)
    db.commit()
    return None
