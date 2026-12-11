import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

import httpx
import redis
from sqlalchemy.orm import Session

from ..config import settings
from ..exceptions import ApiException
from ..models import Account, Role, User
from ..schemas import (
    AccountResponse,
    AuthResponse,
    LoginOtpPromptResponse,
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    ResendOtpRequest,
    UserSummaryResponse,
    VerifyOtpRequest,
)
from ..security import create_access_token, hash_password, verify_password
from . import account_service

logger = logging.getLogger("account-service.auth")

LOGIN_OTP_EXPIRY_MINUTES = 5
LOGIN_OTP_RESEND_COOLDOWN_SECONDS = 60
MAX_OTP_ATTEMPTS = 5
AUTH_LOGIN_OTP_TOPIC = "auth.login.otp"

OTP_KEY_PREFIX = "login:otp:"
ATTEMPTS_KEY_PREFIX = "login:otp:attempts:"
COOLDOWN_KEY_PREFIX = "login:otp:cooldown:"
JWT_BLACKLIST_PREFIX = "jwt:blacklist:"


def _hash_otp(username: str, otp: str) -> str:
    return hashlib.sha256(f"{username}:{otp}".encode("utf-8")).hexdigest()


def _mask_email(email: str) -> str:
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    if len(local) <= 1:
        return f"***@{domain}"
    return f"{local[0]}***{local[-1]}@{domain}"


def _record_opening_deposit_ledger(account_number: str, initial_deposit: Decimal) -> None:
    payload = {
        "accountNumber": account_number,
        "amount": str(initial_deposit),
        "description": "Opening account deposit",
        "idempotencyKey": f"OPENING-{account_number}",
    }
    try:
        resp = httpx.post(
            f"{settings.transaction_service_url}/api/v1/transactions/internal/opening-deposit",
            json=payload,
            headers={
                "X-Internal-Secret": settings.internal_gateway_secret,
                "X-Service-Name": "account-service",
            },
            timeout=10.0,
        )
        resp.raise_for_status()
    except Exception as exc:
        logger.error("Failed to record opening deposit ledger for account %s: %s", account_number, exc)
        raise ApiException(503, "Unable to complete registration ledger entry right now. Please try again.")


def register_user(db: Session, request: RegisterRequest) -> RegisterResponse:
    logger.info(
        "Registration attempt for username='%s', email='%s', initialDeposit=%s",
        request.username,
        request.email,
        request.initial_deposit,
    )

    if request.role and request.role.strip() and request.role.strip().upper() != "USER":
        logger.warning("Rejected registration for '%s': attempted privileged role '%s'", request.username, request.role)
        raise ApiException(403, "Public registration cannot assign privileged roles. Only USER role is allowed.")

    if request.password != request.confirm_password:
        logger.warning("Registration failed for '%s': password confirmation mismatch", request.username)
        raise ApiException(400, "Password and confirm password do not match.")

    if request.initial_deposit is None or request.initial_deposit <= Decimal("0"):
        raise ApiException(400, "Initial deposit must be greater than zero.")

    normalized_username = request.username.strip().lower()
    normalized_email = request.email.strip().lower()

    if db.query(User.id).filter(User.username == normalized_username).first():
        logger.warning("Registration rejected: duplicate username '%s'", normalized_username)
        raise ApiException(409, "Username is already registered. Please choose another.")

    if (
        db.query(User.id).filter(User.email == normalized_email).first()
        or db.query(Account.id).filter(Account.email == normalized_email).first()
    ):
        logger.warning("Registration rejected: duplicate email '%s'", normalized_email)
        raise ApiException(409, "Email address is already registered.")

    try:
        user = User(
            full_name=request.full_name.strip(),
            username=normalized_username,
            email=normalized_email,
            password_hash=hash_password(request.password),
            role=Role.USER,
            enabled=True,
        )
        db.add(user)
        db.flush()

        account = account_service.create_account_for_user(
            db=db,
            user=user,
            initial_deposit=request.initial_deposit,
            account_type=request.account_type,
            phone=request.phone,
        )
        user.account_number = account.account_number
        db.flush()

        _record_opening_deposit_ledger(account.account_number, request.initial_deposit)
        db.commit()
        db.refresh(user)
        db.refresh(account)
    except Exception:
        db.rollback()
        raise

    logger.info("Registered new user '%s' with account %s", user.username, account.account_number)
    return RegisterResponse(
        message="Registration completed successfully. Your bank account has been created.",
        user=UserSummaryResponse.model_validate(user),
        account=AccountResponse.model_validate(account),
    )


def login_user(db: Session, redis_client: redis.Redis, request: LoginRequest) -> LoginOtpPromptResponse:
    normalized_username = request.username.strip().lower()
    logger.info("Login attempt for username='%s'", normalized_username)

    user = db.query(User).filter(User.username == normalized_username).first()
    if not user:
        logger.warning("Login failed: username '%s' not found", normalized_username)
        raise ApiException(401, "Invalid username or password.")

    if not user.enabled:
        logger.warning("Login blocked: user '%s' is disabled", normalized_username)
        raise ApiException(403, "Your user account is disabled. Please contact support.")

    if not verify_password(request.password, user.password_hash):
        logger.warning("Login failed: invalid password for username '%s'", normalized_username)
        raise ApiException(401, "Invalid username or password.")

    return _issue_and_send_login_otp(user, redis_client)


def resend_login_otp(db: Session, redis_client: redis.Redis, request: ResendOtpRequest) -> LoginOtpPromptResponse:
    normalized_username = request.username.strip().lower()
    logger.info("Resend login OTP requested for username='%s'", normalized_username)

    user = db.query(User).filter(User.username == normalized_username).first()
    if not user:
        raise ApiException(404, "User not found.")

    if not user.enabled:
        raise ApiException(403, "Your user account is disabled. Please contact support.")

    cooldown_key = f"{COOLDOWN_KEY_PREFIX}{normalized_username}"
    remaining = redis_client.ttl(cooldown_key)
    if remaining is not None and remaining > 0:
        logger.warning("Resend OTP throttled for '%s': %ss cooldown remaining", normalized_username, remaining)
        raise ApiException(429, f"Please wait {remaining} seconds before requesting a new OTP.")

    return _issue_and_send_login_otp(user, redis_client)


def _issue_and_send_login_otp(user: User, redis_client: redis.Redis) -> LoginOtpPromptResponse:
    from ..kafka_worker import publish_event

    username = user.username
    raw_otp = f"{secrets.randbelow(1_000_000):06d}"
    otp_hash = _hash_otp(username, raw_otp)

    redis_client.setex(f"{OTP_KEY_PREFIX}{username}", LOGIN_OTP_EXPIRY_MINUTES * 60, otp_hash)
    redis_client.setex(f"{ATTEMPTS_KEY_PREFIX}{username}", LOGIN_OTP_EXPIRY_MINUTES * 60, "0")
    redis_client.setex(f"{COOLDOWN_KEY_PREFIX}{username}", LOGIN_OTP_RESEND_COOLDOWN_SECONDS, "1")

    publish_event(
        AUTH_LOGIN_OTP_TOPIC,
        username,
        {
            "username": username,
            "fullName": user.full_name,
            "email": user.email,
            "otp": raw_otp,
            "expiryMinutes": LOGIN_OTP_EXPIRY_MINUTES,
        },
    )
    logger.info(
        "LOGIN OTP GENERATED | username=%s | email=%s | otp=%s | expiresIn=%sm",
        username,
        user.email,
        raw_otp,
        LOGIN_OTP_EXPIRY_MINUTES,
    )

    return LoginOtpPromptResponse(
        otp_required=True,
        username=username,
        masked_email=_mask_email(user.email),
        message="OTP sent successfully to your registered email.",
        expires_in_seconds=LOGIN_OTP_EXPIRY_MINUTES * 60,
        resend_cooldown_seconds=LOGIN_OTP_RESEND_COOLDOWN_SECONDS,
    )


def verify_login_otp(db: Session, redis_client: redis.Redis, request: VerifyOtpRequest) -> AuthResponse:
    username = request.username.strip().lower()
    otp_key = f"{OTP_KEY_PREFIX}{username}"
    attempts_key = f"{ATTEMPTS_KEY_PREFIX}{username}"
    cooldown_key = f"{COOLDOWN_KEY_PREFIX}{username}"

    stored_hash = redis_client.get(otp_key)
    if not stored_hash:
        logger.warning("Login OTP verification failed for '%s': OTP missing or expired", username)
        raise ApiException(401, "Your OTP has expired. Please request a new OTP.")

    attempts = redis_client.incr(attempts_key)
    if attempts > MAX_OTP_ATTEMPTS:
        logger.warning("Login OTP locked for '%s': max attempts exceeded", username)
        redis_client.delete(otp_key, attempts_key)
        raise ApiException(429, "Maximum OTP verification attempts exceeded. Please request a new OTP.")

    candidate_hash = _hash_otp(username, request.otp.strip())
    if not hmac.compare_digest(stored_hash, candidate_hash):
        if attempts >= MAX_OTP_ATTEMPTS:
            logger.warning("Login OTP invalidated for '%s' after %s incorrect attempts", username, attempts)
            redis_client.delete(otp_key, attempts_key)
            raise ApiException(429, "Maximum OTP verification attempts exceeded. Please request a new OTP.")
        remaining = MAX_OTP_ATTEMPTS - attempts
        logger.warning("Incorrect login OTP entered for '%s' (attempts=%s/%s)", username, attempts, MAX_OTP_ATTEMPTS)
        raise ApiException(401, f"Incorrect OTP. Please try again. ({remaining} attempts remaining)")

    redis_client.delete(otp_key, attempts_key, cooldown_key)

    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise ApiException(404, "User not found.")

    token = create_access_token(user)
    logger.info("User '%s' authenticated via email OTP (role=%s)", username, user.role.value)

    return AuthResponse(
        access_token=token,
        token_type="Bearer",
        expires_in_seconds=settings.jwt_expiration_ms // 1000,
        user=UserSummaryResponse.model_validate(user),
        message="Login successful. Your account is now accessible.",
    )


def logout_user(redis_client: redis.Redis, token_jti: Optional[str], token_exp: Optional[str]) -> None:
    if not token_jti or not token_jti.strip():
        return
    ttl = settings.jwt_expiration_ms // 1000
    if token_exp and token_exp.strip().isdigit():
        ttl = int(token_exp.strip()) - int(datetime.now(timezone.utc).timestamp())
    if ttl > 0:
        redis_client.setex(f"{JWT_BLACKLIST_PREFIX}{token_jti.strip()}", ttl, "1")
        logger.info("JWT blacklisted on logout (jti=%s, ttl=%ss)", token_jti.strip(), ttl)


def get_user_by_username(db: Session, username: str) -> UserSummaryResponse:
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise ApiException(404, "User not found.")
    return UserSummaryResponse.model_validate(user)


def bootstrap_admin(db: Session) -> None:
    if not settings.admin_bootstrap_enabled:
        return
    if not settings.admin_password or not settings.admin_password.strip():
        logger.warning("Admin bootstrap skipped: ADMIN_PASSWORD is not configured.")
        return

    username = settings.admin_username.strip().lower()
    email = settings.admin_email.strip().lower()
    if db.query(User.id).filter((User.username == username) | (User.email == email)).first():
        logger.info("Admin bootstrap account '%s' already exists.", username)
        return

    admin = User(
        full_name=settings.admin_full_name.strip(),
        username=username,
        email=email,
        password_hash=hash_password(settings.admin_password),
        role=Role.ADMIN,
        account_number=None,
        enabled=True,
    )
    db.add(admin)
    db.commit()
    logger.info("Bootstrapped initial ADMIN account with username '%s'", username)
