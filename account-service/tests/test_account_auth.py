import hashlib
from decimal import Decimal
from unittest.mock import patch

import jwt
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import Base
from app.exceptions import ApiException
from app.routers import accounts as accounts_router
from app.routers import admin as admin_router
from app.routers import auth as auth_router
from app.schemas import LoginRequest, RegisterRequest, ResendOtpRequest, VerifyOtpRequest
from app.security import get_current_user, require_admin


class FakeRedis:
    def __init__(self):
        self.store = {}
        self.ttls = {}

    def setex(self, key, seconds, value):
        self.store[key] = str(value)
        self.ttls[key] = seconds

    def get(self, key):
        return self.store.get(key)

    def ttl(self, key):
        return self.ttls.get(key, -2)

    def incr(self, key):
        val = int(self.store.get(key, "0")) + 1
        self.store[key] = str(val)
        return val

    def delete(self, *keys):
        for k in keys:
            self.store.pop(k, None)
            self.ttls.pop(k, None)


def create_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)()


def test_registration_login_otp_and_rbac():
    db = create_session()
    fake_redis = FakeRedis()

    try:
        with patch("app.services.auth_service._record_opening_deposit_ledger") as mock_ledger, \
             patch("app.kafka_worker.publish_event") as mock_kafka:

            # 1. Reject privileged role during public registration
            with pytest.raises(ApiException) as exc_info:
                auth_router.register(
                    RegisterRequest(
                        fullName="Attacker",
                        username="attacker",
                        email="att@example.com",
                        password="Password123!",
                        confirmPassword="Password123!",
                        initialDeposit=Decimal("1000.00"),
                        role="ADMIN",
                    ),
                    db=db,
                )
            assert exc_info.value.status_code == 403

            # 2. Successful registration
            reg = auth_router.register(
                RegisterRequest(
                    fullName="Aarav Sharma",
                    username="aarav",
                    email="aarav@example.com",
                    password="Password123!",
                    confirmPassword="Password123!",
                    initialDeposit=Decimal("5000.00"),
                ),
                db=db,
            )
            assert reg.user.role.value == "USER"
            acct_num = reg.account.account_number
            assert len(acct_num) == 12
            mock_ledger.assert_called_once()

            # 3. Duplicate username -> 409
            with pytest.raises(ApiException) as dup_exc:
                auth_router.register(
                    RegisterRequest(
                        fullName="Dup",
                        username="aarav",
                        email="other@example.com",
                        password="Password123!",
                        confirmPassword="Password123!",
                        initialDeposit=Decimal("1000.00"),
                    ),
                    db=db,
                )
            assert dup_exc.value.status_code == 409

            # 4. Login Step 1 -> hashed OTP stored in Redis & Kafka published
            login_resp = auth_router.login(
                LoginRequest(username="aarav", password="Password123!"),
                db=db,
                redis_client=fake_redis,
            )
            assert login_resp.otp_required is True
            raw_otp = mock_kafka.call_args[0][2]["otp"]
            assert fake_redis.get("login:otp:aarav") == hashlib.sha256(f"aarav:{raw_otp}".encode()).hexdigest()

            # 5. Resend during cooldown -> 429
            with pytest.raises(ApiException) as cd_exc:
                auth_router.resend_otp(ResendOtpRequest(username="aarav"), db=db, redis_client=fake_redis)
            assert cd_exc.value.status_code == 429

            # 6. Wrong OTP -> 401
            with pytest.raises(ApiException) as bad_otp_exc:
                auth_router.verify_otp(VerifyOtpRequest(username="aarav", otp="000000"), db=db, redis_client=fake_redis)
            assert bad_otp_exc.value.status_code == 401

            # 7. Valid OTP -> JWT issued & OTP deleted
            auth_resp = auth_router.verify_otp(
                VerifyOtpRequest(username="aarav", otp=raw_otp),
                db=db,
                redis_client=fake_redis,
            )
            claims = jwt.decode(auth_resp.access_token, settings.jwt_secret, algorithms=["HS256"])
            assert claims["role"] == "USER"
            assert claims["accountNumber"] == acct_num
            assert fake_redis.get("login:otp:aarav") is None

            # 8. Ownership & RBAC checks
            user_principal = get_current_user(
                x_internal_secret=settings.internal_gateway_secret,
                x_service_name=None,
                x_user_id=claims["userId"],
                x_username="aarav",
                x_user_role="USER",
                x_account_number=acct_num,
            )
            own = accounts_router.get_account(acct_num, principal=user_principal, db=db)
            assert own.account_number == acct_num

            with pytest.raises(ApiException) as other_exc:
                accounts_router.get_account("999988887777", principal=user_principal, db=db)
            assert other_exc.value.status_code == 403

            with pytest.raises(ApiException) as rbac_exc:
                require_admin(user_principal)
            assert rbac_exc.value.status_code == 403

            admin_principal = get_current_user(
                x_internal_secret=settings.internal_gateway_secret,
                x_service_name=None,
                x_user_id="admin-1",
                x_username="admin",
                x_user_role="ADMIN",
                x_account_number=None,
            )
            users_page = admin_router.get_all_users(search="", page=0, size=10, principal=admin_principal, db=db)
            assert users_page.total_elements == 1
    finally:
        db.close()
