from datetime import datetime
from decimal import Decimal
from typing import Generic, List, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from pydantic.alias_generators import to_camel

from .models import AccountStatus, AccountType, Role

T = TypeVar("T")


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class RegisterRequest(CamelModel):
    full_name: str = Field(min_length=2, max_length=100)
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailStr
    phone: Optional[str] = None
    password: str = Field(min_length=8, max_length=100)
    confirm_password: str
    initial_deposit: Decimal = Field(gt=Decimal("0"))
    account_type: AccountType = AccountType.SAVINGS
    role: Optional[str] = None

    @field_validator("full_name", "username")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Field must not be blank")
        return v.strip()


class CreateAccountRequest(CamelModel):
    account_holder_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    phone: str = Field(min_length=1)
    account_type: AccountType
    initial_deposit: Decimal = Field(gt=Decimal("0"))


class LoginRequest(CamelModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class VerifyOtpRequest(CamelModel):
    username: str = Field(min_length=1)
    otp: str = Field(pattern=r"^\d{6}$")


class ResendOtpRequest(CamelModel):
    username: str = Field(min_length=1)


class UserSummaryResponse(CamelModel):
    id: str
    full_name: str
    username: str
    email: str
    role: Role
    account_number: Optional[str] = None
    enabled: bool
    created_at: Optional[datetime] = None


class AccountResponse(CamelModel):
    id: str
    user_id: Optional[str] = None
    account_number: str
    account_holder_name: str
    email: str
    phone: str
    account_type: AccountType
    status: AccountStatus
    balance: Decimal
    daily_transaction_limit: Decimal
    created_at: Optional[datetime] = None


class RegisterResponse(CamelModel):
    message: str
    user: UserSummaryResponse
    account: AccountResponse


class LoginOtpPromptResponse(CamelModel):
    otp_required: bool
    username: str
    masked_email: str
    message: str
    expires_in_seconds: int
    resend_cooldown_seconds: int


class AuthResponse(CamelModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in_seconds: int
    user: UserSummaryResponse
    message: str


class AccountContactResponse(CamelModel):
    account_number: str
    account_holder_name: str
    email: str


class AdminUserAccountResponse(CamelModel):
    user_id: str
    full_name: str
    username: str
    email: str
    role: Role
    enabled: bool
    account_number: Optional[str] = None
    account_type: Optional[AccountType] = None
    account_status: Optional[AccountStatus] = None
    balance: Optional[Decimal] = None
    created_at: Optional[datetime] = None


class PageResponse(CamelModel, Generic[T]):
    content: List[T]
    number: int
    size: int
    total_elements: int
    total_pages: int
