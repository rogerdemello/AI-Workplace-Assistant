from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import List, Optional
from uuid import UUID

from ...database import get_db
from ...schemas.mood import MoodCreate, MoodResponse, MoodTrendResponse
from ...auth import get_current_user
from ...models.user import User
from ...auth.scope import can_view_employee, is_hr_or_admin
from ...services.mood_service import log_mood, get_mood_history, get_mood_trend

router = APIRouter(prefix="/mood", tags=["mood"])


@router.post("", response_model=MoodResponse, status_code=status.HTTP_201_CREATED)
def create_mood(
    mood_data: MoodCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    record = log_mood(
        db=db,
        user_id=current_user.id,
        mood_emoji=mood_data.mood_emoji,
        mood_score=mood_data.mood_score,
        note=mood_data.note
    )
    return record


@router.get("/{user_id}", response_model=List[MoodResponse])
def get_mood(
    user_id: UUID,
    days: int = Query(7, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Self, HR/admin, or the employee's direct manager only.
    if not can_view_employee(db, current_user, user_id):
        raise HTTPException(status_code=403, detail="Not authorized to view this user's mood history")

    records = get_mood_history(db=db, user_id=user_id, days=days)
    if user_id != current_user.id and not is_hr_or_admin(current_user):
        # Free-text notes are private to the employee (and HR); managers get scores only.
        records = [{**r, "note": None} for r in records]
    return records


@router.get("/{user_id}/trend", response_model=MoodTrendResponse)
def get_trend(
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not can_view_employee(db, current_user, user_id):
        raise HTTPException(status_code=403, detail="Not authorized to view this user's mood trend")
    
    trend = get_mood_trend(db=db, user_id=user_id)
    return trend