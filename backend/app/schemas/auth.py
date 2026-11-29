from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from typing import Optional
from uuid import UUID

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., max_length=128)
    name: str = Field(..., min_length=1, max_length=120)
    employee_id: Optional[str] = Field(default=None, max_length=64)
    designation: Optional[str] = Field(default=None, max_length=120)

    @field_validator("email")
    @classmethod
    def _lower_email(cls, v):
        return str(v).strip().lower()

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("Name must not be blank")
        return v

    @field_validator("password")
    @classmethod
    def _strong_password(cls, v):
        from ..auth.password_policy import validate_password_strength
        validate_password_strength(v)
        return v

class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(..., max_length=256)

    @field_validator("email")
    @classmethod
    def _lower_email(cls, v):
        return str(v).strip().lower()

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    user_id: Optional[UUID] = None

class UserResponse(BaseModel):
    id: UUID
    email: str
    name: str
    role: str
    employee_id: Optional[str] = None
    designation: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
