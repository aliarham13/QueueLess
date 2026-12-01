from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class CustomerEmailVerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=150,
    )
    email: EmailStr


class CustomerEmailVerificationConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(
        min_length=32,
        max_length=256,
    )


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: EmailStr
    created_at: datetime


class CustomerAuthResponse(BaseModel):
    access_token: str
    expires_in: int
    token_type: str = "bearer"
    customer: CustomerResponse


class CustomerMessageResponse(BaseModel):
    message: str