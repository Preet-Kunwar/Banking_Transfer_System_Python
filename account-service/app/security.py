import hmac
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, Header

from .config import settings
from .exceptions import ApiException
from .models import User


@dataclass
class AuthenticatedUser:
    user_id: Optional[str]
    username: Optional[str]
    role: Optional[str]
    account_number: Optional[str]
    internal_service: bool = False


def hash_password(raw_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(raw_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(raw_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(raw_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(milliseconds=settings.jwt_expiration_ms)
    payload = {
        "jti": str(uuid.uuid4()),
        "sub": user.username,
        "userId": user.id,
        "role": user.role.value,
        "fullName": user.full_name,
        "email": user.email,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    if user.account_number:
        payload["accountNumber"] = user.account_number
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def get_current_user(
    x_internal_secret: Optional[str] = Header(default=None),
    x_service_name: Optional[str] = Header(default=None),
    x_user_id: Optional[str] = Header(default=None),
    x_username: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
    x_account_number: Optional[str] = Header(default=None),
) -> AuthenticatedUser:
    if not x_internal_secret or not hmac.compare_digest(x_internal_secret, settings.internal_gateway_secret):
        raise ApiException(401, "Authentication is required. Please log in.")

    is_internal = bool(x_service_name and x_service_name.strip())
    role = x_user_role.strip().upper() if x_user_role else None
    if not is_internal and not role:
        raise ApiException(401, "Authentication is required. Please log in.")

    return AuthenticatedUser(
        user_id=x_user_id,
        username=x_service_name if is_internal and not x_username else x_username,
        role=role,
        account_number=x_account_number or None,
        internal_service=is_internal,
    )


def require_admin(principal: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    if (principal.role or "").upper() != "ADMIN":
        raise ApiException(403, "You are not authorized to access this resource.")
    return principal


def require_internal(principal: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    if not principal.internal_service:
        raise ApiException(403, "You are not authorized to access this resource.")
    return principal


def require_internal_or_admin(principal: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    if not principal.internal_service and (principal.role or "").upper() != "ADMIN":
        raise ApiException(403, "You are not authorized to access this resource.")
    return principal


def enforce_account_ownership(account_number: str, principal: AuthenticatedUser) -> None:
    if principal.internal_service or (principal.role or "").upper() == "ADMIN":
        return
    if not principal.account_number or principal.account_number != account_number:
        raise ApiException(403, "You are not authorized to access another user's account.")
