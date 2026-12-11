import logging
import math
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

import redis
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..exceptions import ApiException
from ..models import Transaction, TransactionStatus, TransactionType
from ..schemas import (
    AccountTransactionSummaryResponse,
    OpeningDepositRequest,
    PageResponse,
    TransactionResponse,
    TransferRequest,
)
from . import account_client

logger = logging.getLogger("transaction-service.service")

TRANSACTION_INITIATED_TOPIC = "transaction.initiated"
TRANSACTION_COMPLETED_TOPIC = "transaction.completed"
TRANSACTION_REFUNDED_TOPIC = "transaction.refunded"
FRAUD_DETECTED_TOPIC = "fraud.detected"
IDEMPOTENCY_LOCK_PREFIX = "tx:idempotency:"


def _publish(topic: str, key: str, payload: dict) -> None:
    from ..kafka_worker import publish_event
    publish_event(topic, key, payload)


def transfer(
    db: Session,
    redis_client: redis.Redis,
    request: TransferRequest,
    idempotency_key: Optional[str] = None,
) -> TransactionResponse:
    if request.sender_account_number == request.receiver_account_number:
        logger.warning("Rejected self-transfer attempt on account %s", request.sender_account_number)
        raise ApiException(400, "Cannot transfer money to your own account.")

    lock_key = None
    if idempotency_key and idempotency_key.strip():
        idem = idempotency_key.strip()
        existing = db.query(Transaction).filter(Transaction.idempotency_key == idem).first()
        if existing:
            logger.info("Returning existing transaction for idempotencyKey %s", idem)
            return TransactionResponse.model_validate(existing)

        lock_key = f"{IDEMPOTENCY_LOCK_PREFIX}{request.sender_account_number}:{idem}"
        acquired = redis_client.set(lock_key, "LOCKED", nx=True, ex=60)
        if not acquired:
            retry_existing = db.query(Transaction).filter(Transaction.idempotency_key == idem).first()
            if retry_existing:
                return TransactionResponse.model_validate(retry_existing)
            raise ApiException(409, "Duplicate transaction request detected. Please wait before retrying.")

    try:
        receiver = account_client.get_account_internal(request.receiver_account_number)
        if not receiver or str(receiver.get("status", "")).upper() != "ACTIVE":
            logger.warning(
                "Transfer rejected: receiver account %s status is %s",
                request.receiver_account_number,
                receiver.get("status") if receiver else "NULL",
            )
            raise ApiException(400, "Receiver account is not active and cannot receive transfers.")

        logger.info(
            "SAGA START - Transfer: %s -> %s amount: %s",
            request.sender_account_number,
            request.receiver_account_number,
            request.amount,
        )

        # SAGA STEP 1: Deduct from sender
        account_client.deduct_balance(request.sender_account_number, request.amount)

        tx = Transaction(
            sender_account_number=request.sender_account_number,
            receiver_account_number=request.receiver_account_number,
            amount=request.amount,
            type=TransactionType.TRANSFER,
            status=TransactionStatus.PROCESSING,
            description=request.description,
            reference_number=str(uuid.uuid4()),
            idempotency_key=idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None,
        )
        db.add(tx)
        db.commit()
        db.refresh(tx)
        logger.info("Transaction saved as PROCESSING: %s", tx.id)

        # SAGA STEP 2: Publish for fraud check
        _publish(
            TRANSACTION_INITIATED_TOPIC,
            tx.id,
            {
                "transactionId": tx.id,
                "senderAccountNumber": tx.sender_account_number,
                "receiverAccountNumber": tx.receiver_account_number,
                "amount": str(tx.amount),
                "description": tx.description,
            },
        )
        logger.info("SAGA STEP 2 - TransactionInitiatedEvent published: %s", tx.id)
        return TransactionResponse.model_validate(tx)
    except Exception:
        if lock_key:
            redis_client.delete(lock_key)
        raise


def record_opening_deposit(db: Session, request: OpeningDepositRequest) -> TransactionResponse:
    existing = db.query(Transaction).filter(Transaction.idempotency_key == request.idempotency_key).first()
    if existing:
        logger.info("Opening deposit already recorded for idempotencyKey %s", request.idempotency_key)
        return TransactionResponse.model_validate(existing)

    tx = Transaction(
        sender_account_number="BANK_OPENING",
        receiver_account_number=request.account_number,
        amount=request.amount,
        type=TransactionType.DEPOSIT,
        status=TransactionStatus.COMPLETED,
        description=request.description.strip() if request.description and request.description.strip() else "Opening account deposit",
        reference_number=str(uuid.uuid4()),
        idempotency_key=request.idempotency_key,
        completed_at=datetime.now(timezone.utc),
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    logger.info("Recorded opening deposit ledger %s for account %s", tx.id, request.account_number)
    return TransactionResponse.model_validate(tx)


def find_transaction(db: Session, transaction_id: str) -> Transaction:
    tx = db.query(Transaction).filter(Transaction.id == transaction_id).first()
    if not tx:
        raise ApiException(404, f"Transaction not found: {transaction_id}")
    return tx


def get_transaction(db: Session, transaction_id: str) -> TransactionResponse:
    return TransactionResponse.model_validate(find_transaction(db, transaction_id))


def get_transaction_history(db: Session, account_number: str) -> List[TransactionResponse]:
    rows = (
        db.query(Transaction)
        .filter(
            or_(
                Transaction.sender_account_number == account_number,
                Transaction.receiver_account_number == account_number,
            )
        )
        .order_by(Transaction.created_at.desc(), Transaction.id.desc())
        .all()
    )
    return [TransactionResponse.model_validate(r) for r in rows]


def get_transaction_history_paged(
    db: Session, account_number: str, page: int, size: int
) -> PageResponse[TransactionResponse]:
    q = db.query(Transaction).filter(
        or_(
            Transaction.sender_account_number == account_number,
            Transaction.receiver_account_number == account_number,
        )
    )
    total = q.count()
    rows = q.order_by(Transaction.created_at.desc(), Transaction.id.desc()).offset(page * size).limit(size).all()
    total_pages = math.ceil(total / size) if size > 0 else 0
    return PageResponse(
        content=[TransactionResponse.model_validate(r) for r in rows],
        number=page,
        size=size,
        total_elements=total,
        total_pages=total_pages,
    )


def get_account_summary(db: Session, account_number: str) -> AccountTransactionSummaryResponse:
    total_credited = (
        db.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.receiver_account_number == account_number,
            Transaction.status == TransactionStatus.COMPLETED,
        )
        .scalar()
    )
    total_debited = (
        db.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.sender_account_number == account_number,
            Transaction.status == TransactionStatus.COMPLETED,
        )
        .scalar()
    )
    total_count = (
        db.query(Transaction)
        .filter(
            or_(
                Transaction.sender_account_number == account_number,
                Transaction.receiver_account_number == account_number,
            )
        )
        .count()
    )
    return AccountTransactionSummaryResponse(
        account_number=account_number,
        total_credited=Decimal(str(total_credited or 0)),
        total_debited=Decimal(str(total_debited or 0)),
        total_transactions=total_count,
    )


def search_admin_transactions(
    db: Session,
    search: str,
    status: Optional[TransactionStatus],
    account_number: str,
    page: int,
    size: int,
) -> PageResponse[TransactionResponse]:
    q = db.query(Transaction)
    if status is not None:
        q = q.filter(Transaction.status == status)
    if account_number and account_number.strip():
        acct = account_number.strip()
        q = q.filter(
            or_(
                Transaction.sender_account_number == acct,
                Transaction.receiver_account_number == acct,
            )
        )
    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        q = q.filter(
            or_(
                func.lower(Transaction.id).like(term),
                func.lower(func.coalesce(Transaction.reference_number, "")).like(term),
                func.lower(Transaction.sender_account_number).like(term),
                func.lower(Transaction.receiver_account_number).like(term),
                func.lower(func.coalesce(Transaction.description, "")).like(term),
            )
        )
    total = q.count()
    rows = q.order_by(Transaction.created_at.desc(), Transaction.id.desc()).offset(page * size).limit(size).all()
    total_pages = math.ceil(total / size) if size > 0 else 0
    return PageResponse(
        content=[TransactionResponse.model_validate(r) for r in rows],
        number=page,
        size=size,
        total_elements=total,
        total_pages=total_pages,
    )


def get_flagged_or_held_transactions(db: Session, page: int, size: int) -> PageResponse[TransactionResponse]:
    statuses = [TransactionStatus.FLAGGED, TransactionStatus.PENDING_VERIFICATION, TransactionStatus.FAILED]
    q = db.query(Transaction).filter(Transaction.status.in_(statuses))
    total = q.count()
    rows = q.order_by(Transaction.created_at.desc(), Transaction.id.desc()).offset(page * size).limit(size).all()
    total_pages = math.ceil(total / size) if size > 0 else 0
    return PageResponse(
        content=[TransactionResponse.model_validate(r) for r in rows],
        number=page,
        size=size,
        total_elements=total,
        total_pages=total_pages,
    )


def get_transaction_stats(db: Session) -> dict:
    total_volume = (
        db.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(Transaction.status == TransactionStatus.COMPLETED)
        .scalar()
    )
    return {
        "totalTransactions": db.query(Transaction).count(),
        "completedTransactions": db.query(Transaction).filter(Transaction.status == TransactionStatus.COMPLETED).count(),
        "failedTransactions": db.query(Transaction).filter(Transaction.status == TransactionStatus.FAILED).count(),
        "flaggedTransactions": db.query(Transaction).filter(Transaction.status == TransactionStatus.FLAGGED).count(),
        "pendingOrOnHoldTransactions": db.query(Transaction)
        .filter(
            Transaction.status.in_(
                [TransactionStatus.PENDING, TransactionStatus.PROCESSING, TransactionStatus.PENDING_VERIFICATION]
            )
        )
        .count(),
        "totalVolume": str(Decimal(str(total_volume or 0))),
    }


def verify_otp(db: Session, redis_client: redis.Redis, transaction_id: str, otp: str) -> TransactionResponse:
    logger.info("OTP verification request for transaction: %s", transaction_id)
    tx = find_transaction(db, transaction_id)

    if tx.status != TransactionStatus.PENDING_VERIFICATION:
        raise ApiException(
            400,
            f"Transaction is not awaiting OTP verification (current status: {tx.status.value}).",
        )

    otp_key = f"verification:otp{transaction_id}"
    stored_otp = redis_client.get(otp_key)

    if stored_otp is None:
        logger.warning("OTP expired for transaction: %s", transaction_id)
        _compensate_transaction(db, tx, "Your OTP has expired. Transaction cancelled and amount refunded.")
        return TransactionResponse.model_validate(tx)

    if stored_otp != (otp or "").strip():
        logger.warning("Incorrect OTP entered - blocking account and refunding transaction: %s", transaction_id)
        redis_client.delete(otp_key)
        _block_account_and_compensate(
            db,
            tx,
            "Incorrect OTP entered. Transaction declined, amount refunded, and account blocked for security.",
        )
        return TransactionResponse.model_validate(tx)

    logger.info("OTP verified - completing transaction: %s", transaction_id)
    redis_client.delete(otp_key)
    account_client.activate_account(tx.sender_account_number)
    _complete_transaction(db, tx)
    return TransactionResponse.model_validate(tx)


def _compensate_transaction(db: Session, tx: Transaction, reason: str) -> None:
    logger.warning("SAGA COMPENSATION - refunding %s amount %s", tx.sender_account_number, tx.amount)
    account_client.credit_balance(tx.sender_account_number, Decimal(tx.amount))
    tx.status = TransactionStatus.FLAGGED
    tx.failure_reason = reason
    db.commit()
    db.refresh(tx)

    _publish(
        TRANSACTION_REFUNDED_TOPIC,
        tx.id,
        {
            "transactionId": tx.id,
            "senderAccountNumber": tx.sender_account_number,
            "amount": str(tx.amount),
            "reason": reason,
        },
    )
    logger.info("SAGA COMPENSATION COMPLETE - %s refunded to %s", tx.amount, tx.sender_account_number)


def _block_account_and_compensate(db: Session, tx: Transaction, reason: str) -> None:
    _publish(
        FRAUD_DETECTED_TOPIC,
        tx.sender_account_number,
        {
            "transactionId": tx.id,
            "accountNumber": tx.sender_account_number,
            "reason": reason,
        },
    )
    logger.warning("fraud.detected published - account %s will be blocked", tx.sender_account_number)
    _compensate_transaction(db, tx, reason)


def _complete_transaction(db: Session, tx: Transaction) -> None:
    tx.status = TransactionStatus.COMPLETED
    tx.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(tx)

    _publish(
        TRANSACTION_COMPLETED_TOPIC,
        tx.id,
        {
            "transactionId": tx.id,
            "senderAccountNumber": tx.sender_account_number,
            "receiverAccountNumber": tx.receiver_account_number,
            "amount": str(tx.amount),
            "description": tx.description,
        },
    )
    logger.info("SAGA COMPLETE - Transaction %s completed", tx.id)


def process_clean_result(db: Session, transaction_id: str) -> None:
    tx = find_transaction(db, transaction_id)
    if tx.status != TransactionStatus.PROCESSING:
        logger.warning("Transaction %s not PROCESSING - skipping", transaction_id)
        return
    _complete_transaction(db, tx)
