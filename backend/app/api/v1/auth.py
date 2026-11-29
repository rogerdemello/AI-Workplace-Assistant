from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...config import live_setting
from ...database import get_db
from pydantic import BaseModel, Field, field_validator
from ...schemas.auth import UserCreate, UserLogin, Token, UserResponse
from ...models.user import User, UserRole, UserStatus
from ...auth import create_access_token, hash_password, verify_password, get_current_user
from ...auth import login_throttle

router = APIRouter(prefix="/auth", tags=["auth"])

# A valid bcrypt hash of a random string: verified against when the account does
# not exist so unknown-user and wrong-password logins take the same time.
_DUMMY_HASH = hash_password("dummy-password-for-timing-equalisation")


def _registration_allowed(email: str) -> bool:
    if not live_setting("ALLOW_SELF_REGISTRATION"):
        return False
    domains = [d.strip().lower().lstrip("@") for d in str(live_setting("SELF_REGISTRATION_ALLOWED_DOMAINS") or "").split(",") if d.strip()]
    if not domains:
        return True
    return email.rsplit("@", 1)[-1].lower() in domains


@router.post("/register", response_model=UserResponse)
def register(user: UserCreate, db: Session = Depends(get_db)):
    if not _registration_allowed(user.email):
        # Self-registration is off by default: HR invites users via POST /users.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is disabled. Ask HR to create your account.",
        )
    existing = db.query(User).filter(func.lower(User.email) == user.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    db_user = User(
        email=user.email,
        name=user.name,
        hashed_password=hash_password(user.password),
        employee_id=user.employee_id,
        designation=user.designation,
        role=UserRole.employee,
        status=UserStatus.active
    )
    db.add(db_user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or employee ID is already in use",
        )
    db.refresh(db_user)
    return db_user

@router.post("/login", response_model=Token)
def login(user: UserLogin, db: Session = Depends(get_db)):
    if login_throttle.is_locked(user.email):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed sign-in attempts. Try again later.",
        )
    db_user = db.query(User).filter(func.lower(User.email) == user.email).first()
    if db_user:
        valid = verify_password(user.password, str(db_user.hashed_password))
    else:
        verify_password(user.password, _DUMMY_HASH)
        valid = False
    if not valid:
        login_throttle.record_failure(user.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )
    login_throttle.record_success(user.email)

    access_token = create_access_token(data={"sub": str(db_user.id), "role": db_user.role.value})
    return {"access_token": access_token, "token_type": "bearer"}

@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


class PasswordChange(BaseModel):
    current_password: str = Field(..., max_length=256)
    new_password: str = Field(..., max_length=128)

    @field_validator("new_password")
    @classmethod
    def _strong(cls, v):
        from ...auth.password_policy import validate_password_strength
        validate_password_strength(v)
        return v


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: PasswordChange,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Let a signed-in user replace their password (e.g. the invite's temporary one)."""
    if not verify_password(payload.current_password, str(current_user.hashed_password)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New password must differ from the current one")
    current_user.hashed_password = hash_password(payload.new_password)
    db.commit()
    return None
