from decimal import Decimal
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import Base
from app.exceptions import ApiException
from app.models import Transaction, TransactionStatus, TransactionType
from app.routers import admin as admin_router
from app.routers import transactions as tx_router
from app.schemas import TransferRequest
from app.security import get_current_user, require_admin


class FakeRedis:
    def __init__(self):
        self.store = {}

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.store:
            return False
        self.store[key] = str(value)
        return True

    def setex(self, key, seconds, value):
        self.store[key] = str(value)

    def get(self, key):
        return self.store.get(key)

    def delete(self, *keys):
        for k in keys:
            self.store.pop(k, None)


def create_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)()


def principal(acct="111111111111", role="USER"):
    return get_current_user(
        x_internal_secret=settings.internal_gateway_secret,
        x_service_name=None,
        x_user_id="u-1",
        x_username="user1",
        x_user_role=role,
        x_account_number=acct,
    )


def test_transfer_idempotency_and_rbac():
    db = create_session()
    fake_redis = FakeRedis()
    user_p = principal("111111111111", "USER")
    admin_p = principal("", "ADMIN")

    try:
        with patch("app.services.account_client.get_account_internal") as mock_get_acct, \
             patch("app.services.account_client.deduct_balance") as mock_deduct, \
             patch("app.services.transaction_service._publish") as mock_pub:

            mock_get_acct.return_value = {"accountNumber": "222222222222", "status": "ACTIVE"}

            # 1. Self-transfer rejected
            with pytest.raises(ApiException) as self_exc:
                tx_router.transfer(
                    TransferRequest(
                        senderAccountNumber="111111111111",
                        receiverAccountNumber="111111111111",
                        amount=Decimal("100"),
                    ),
                    idempotency_key=None,
                    principal=user_p,
                    db=db,
                    redis_client=fake_redis,
                )
            assert self_exc.value.status_code == 400

            # 2. Transfer from another user's account -> 403
            with pytest.raises(ApiException) as spoof_exc:
                tx_router.transfer(
                    TransferRequest(
                        senderAccountNumber="999999999999",
                        receiverAccountNumber="222222222222",
                        amount=Decimal("100"),
                    ),
                    idempotency_key=None,
                    principal=user_p,
                    db=db,
                    redis_client=fake_redis,
                )
            assert spoof_exc.value.status_code == 403

            # 3. Valid transfer with Idempotency-Key
            ok_tx = tx_router.transfer(
                TransferRequest(
                    senderAccountNumber="111111111111",
                    receiverAccountNumber="222222222222",
                    amount=Decimal("250"),
                ),
                idempotency_key="idem-100",
                principal=user_p,
                db=db,
                redis_client=fake_redis,
            )
            assert ok_tx.status == TransactionStatus.PROCESSING
            assert ok_tx.created_at.tzinfo is not None
            assert ok_tx.model_dump_json(by_alias=True).find("+00:00") != -1 or ok_tx.model_dump_json(by_alias=True).find("Z") != -1
            mock_deduct.assert_called_once()
            mock_pub.assert_called_once()

            # 4. Duplicate Idempotency-Key returns same tx without second deduct
            dup_tx = tx_router.transfer(
                TransferRequest(
                    senderAccountNumber="111111111111",
                    receiverAccountNumber="222222222222",
                    amount=Decimal("250"),
                ),
                idempotency_key="idem-100",
                principal=user_p,
                db=db,
                redis_client=fake_redis,
            )
            assert dup_tx.id == ok_tx.id
            assert mock_deduct.call_count == 1

            # 5. Admin RBAC & stats
            with pytest.raises(ApiException) as rbac_exc:
                require_admin(user_p)
            assert rbac_exc.value.status_code == 403

            stats = admin_router.get_transaction_stats(principal=admin_p, db=db)
            assert stats["totalTransactions"] == 1

            # 6. Receiver not found -> 404 before deduct
            mock_get_acct.side_effect = ApiException(404, "Receiver account does not exist.")
            with pytest.raises(ApiException) as nf_exc:
                tx_router.transfer(
                    TransferRequest(
                        senderAccountNumber="111111111111",
                        receiverAccountNumber="888888888888",
                        amount=Decimal("50"),
                    ),
                    idempotency_key=None,
                    principal=user_p,
                    db=db,
                    redis_client=fake_redis,
                )
            assert nf_exc.value.status_code == 404
            assert mock_deduct.call_count == 1
    finally:
        db.close()


def test_transaction_otp_verification_workflows():
    db = create_session()
    fake_redis = FakeRedis()
    user_p = principal("111111111111", "USER")

    try:
        for tid in ("tx-ok", "tx-exp", "tx-bad"):
            db.add(
                Transaction(
                    id=tid,
                    sender_account_number="111111111111",
                    receiver_account_number="222222222222",
                    amount=Decimal("4500.00"),
                    type=TransactionType.TRANSFER,
                    status=TransactionStatus.PENDING_VERIFICATION,
                )
            )
        db.commit()

        fake_redis.set("verification:otptx-ok", "123456")
        fake_redis.set("verification:otptx-bad", "654321")

        with patch("app.services.account_client.activate_account") as mock_activate, \
             patch("app.services.account_client.credit_balance") as mock_credit, \
             patch("app.services.transaction_service._publish") as mock_pub:

            ok = tx_router.verify_transaction("tx-ok", otp="123456", principal=user_p, db=db, redis_client=fake_redis)
            assert ok.status == TransactionStatus.COMPLETED
            mock_activate.assert_called_once_with("111111111111")

            exp = tx_router.verify_transaction("tx-exp", otp="123456", principal=user_p, db=db, redis_client=fake_redis)
            assert exp.status == TransactionStatus.FLAGGED
            mock_credit.assert_called_once_with("111111111111", Decimal("4500.00"))

            bad = tx_router.verify_transaction("tx-bad", otp="000000", principal=user_p, db=db, redis_client=fake_redis)
            assert bad.status == TransactionStatus.FLAGGED
            assert mock_credit.call_count == 2
            topics = [c[0][0] for c in mock_pub.call_args_list]
            assert "fraud.detected" in topics
    finally:
        db.close()
