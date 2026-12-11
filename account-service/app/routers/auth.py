from typing import Optional

import redis
from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from ..database import get_db
from ..redis_client import get_redis
from ..schemas import (
    AuthResponse,
    LoginOtpPromptResponse,
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    ResendOtpRequest,
    UserSummaryResponse,
    VerifyOtpRequest,
)
from ..security import AuthenticatedUser, get_current_user
from ..services import auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(request: RegisterRequest, db: Session = Depends(get_db)):
    return auth_service.register_user(db, request)


@router.post("/login", response_model=LoginOtpPromptResponse)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
):
    return auth_service.login_user(db, redis_client, request)


@router.post("/verify-otp", response_model=AuthResponse)
def verify_otp(
    request: VerifyOtpRequest,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
):
    return auth_service.verify_login_otp(db, redis_client, request)


@router.post("/resend-otp", response_model=LoginOtpPromptResponse)
def resend_otp(
    request: ResendOtpRequest,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
):
    return auth_service.resend_login_otp(db, redis_client, request)


@router.post("/logout")
def logout(
    principal: AuthenticatedUser = Depends(get_current_user),
    x_token_jti: Optional[str] = Header(default=None),
    x_token_exp: Optional[str] = Header(default=None),
    redis_client: redis.Redis = Depends(get_redis),
):
    auth_service.logout_user(redis_client, x_token_jti, x_token_exp)
    return {"message": "You have been logged out successfully."}


@router.get("/me", response_model=UserSummaryResponse)
def get_me(
    principal: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return auth_service.get_user_by_username(db, principal.username)
