"""Chat language preference: GET/PUT /me/language."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...auth import get_current_user
from ...database import get_db
from ...models.user import User
from ...services.chat.language import (
    AUTO,
    SUPPORTED_LANGUAGES,
    get_language_preference,
    set_language_preference,
)

router = APIRouter(prefix="/me", tags=["language"])


class LanguageOption(BaseModel):
    code: str
    name: str
    native_name: str


class LanguageSettings(BaseModel):
    #: The stored choice: "auto" (follow what the user writes) or a language code.
    language: str
    #: True when the reply language follows the user's message.
    auto: bool
    supported: List[LanguageOption]


class LanguageUpdate(BaseModel):
    language: str = Field(..., min_length=2, max_length=8, description="'auto' or one of the supported codes")


def _options() -> List[LanguageOption]:
    return [LanguageOption(code=c, name=n, native_name=nn) for c, (n, nn) in SUPPORTED_LANGUAGES.items()]


def _payload(code: str) -> LanguageSettings:
    return LanguageSettings(language=code, auto=code == AUTO, supported=_options())


@router.get("/language", response_model=LanguageSettings)
def get_my_language(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _payload(get_language_preference(db, current_user.id))


@router.put("/language", response_model=LanguageSettings)
def set_my_language(
    body: LanguageUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    code = body.language.strip().lower()
    if code != AUTO and code not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported language '{body.language}'. Use 'auto' or one of: {', '.join(SUPPORTED_LANGUAGES)}.",
        )
    return _payload(set_language_preference(db, current_user.id, code))
