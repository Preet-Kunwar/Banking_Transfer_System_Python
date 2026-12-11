from typing import List, Optional

import redis
from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..exceptions import ApiException
from ..redis_client import get_redis
from ..schemas import (
    AccountTransactionSummaryResponse,
    OpeningDepositRequest,
    PageResponse,
    TransactionResponse,
    TransferRequest,
)
from ..security import (
    AuthenticatedUser,
    enforce_account_ownership,
    get_current_user,
    require_internal,
)
from ..services import transaction_service

router = APIRouter(prefix="/api/v1/transactions", tags=["Transactions"])


@router.post("/transfer", response_model=TransactionResponse, status_code=201)
def transfer(
    request: TransferRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    principal: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
):
    if not principal.internal_service and (principal.role or "").upper() != "ADMIN":
        if not principal.account_number or principal.account_number != request.sender_account_number:
            raise ApiException(403, "You can only initiate transfers from your own account.")
    return transaction_service.transfer(db, redis_client, request, idempotency_key)


@router.post("/internal/opening-deposit", response_model=TransactionResponse, status_code=201)
def record_opening_deposit(
    request: OpeningDepositRequest,
    principal: AuthenticatedUser = Depends(require_internal),
    db: Session = Depends(get_db),
):
    return transaction_service.record_opening_deposit(db, request)


@router.get("/my", response_model=PageResponse[TransactionResponse])
def get_my_history(
    page: int = Query(default=0, ge=0),
    size: int = Query(default=10, ge=1, le=100),
    principal: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not principal.account_number or not principal.account_number.strip():
        raise ApiException(403, "No bank account linked to your user profile.")
    return transaction_service.get_transaction_history_paged(db, principal.account_number, page, size)


@router.get("/my/summary", response_model=AccountTransactionSummaryResponse)
def get_my_summary(
    principal: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not principal.account_number or not principal.account_number.strip():
        raise ApiException(403, "No bank account linked to your user profile.")
    return transaction_service.get_account_summary(db, principal.account_number)


@router.get("/account/{account_number}", response_model=List[TransactionResponse])
def get_history(
    account_number: str,
    principal: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_account_ownership(account_number, principal)
    return transaction_service.get_transaction_history(db, account_number)


@router.get("/account/{account_number}/paged", response_model=PageResponse[TransactionResponse])
def get_history_paged(
    account_number: str,
    page: int = Query(default=0, ge=0),
    size: int = Query(default=10, ge=1, le=100),
    principal: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_account_ownership(account_number, principal)
    return transaction_service.get_transaction_history_paged(db, account_number, page, size)


@router.get("/{transaction_id}", response_model=TransactionResponse)
def get_transaction(
    transaction_id: str,
    principal: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = transaction_service.find_transaction(db, transaction_id)
    if not principal.internal_service and (principal.role or "").upper() != "ADMIN":
        acct = principal.account_number
        is_participant = bool(acct) and acct in (tx.sender_account_number, tx.receiver_account_number)
        if not is_participant:
            raise ApiException(403, "You are not authorized to view this transaction.")
    return TransactionResponse.model_validate(tx)


@router.post("/{transaction_id}/verify", response_model=TransactionResponse)
def verify_transaction(
    transaction_id: str,
    otp: str = Query(...),
    principal: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
):
    tx = transaction_service.find_transaction(db, transaction_id)
    if not principal.internal_service and (principal.role or "").upper() != "ADMIN":
        if not principal.account_number or principal.account_number != tx.sender_account_number:
            raise ApiException(403, "You are not authorized to verify this transaction.")
    return transaction_service.verify_otp(db, redis_client, transaction_id, otp)
