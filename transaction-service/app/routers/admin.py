from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import TransactionStatus
from ..schemas import PageResponse, TransactionResponse
from ..security import AuthenticatedUser, require_admin
from ..services import transaction_service

router = APIRouter(prefix="/api/v1/admin", tags=["Admin Transactions"])


@router.get("/transactions", response_model=PageResponse[TransactionResponse])
def get_all_transactions(
    search: str = Query(default=""),
    status: Optional[TransactionStatus] = Query(default=None),
    account_number: str = Query(default="", alias="accountNumber"),
    page: int = Query(default=0, ge=0),
    size: int = Query(default=10, ge=1, le=100),
    principal: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return transaction_service.search_admin_transactions(db, search, status, account_number, page, size)


@router.get("/transactions/flagged", response_model=PageResponse[TransactionResponse])
def get_flagged_transactions(
    page: int = Query(default=0, ge=0),
    size: int = Query(default=10, ge=1, le=100),
    principal: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return transaction_service.get_flagged_or_held_transactions(db, page, size)


@router.get("/transactions/account/{account_number}", response_model=PageResponse[TransactionResponse])
def get_account_transactions(
    account_number: str,
    page: int = Query(default=0, ge=0),
    size: int = Query(default=10, ge=1, le=100),
    principal: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return transaction_service.get_transaction_history_paged(db, account_number, page, size)


@router.get("/transactions/{transaction_id}", response_model=TransactionResponse)
def get_transaction_details(
    transaction_id: str,
    principal: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return transaction_service.get_transaction(db, transaction_id)


@router.get("/stats/transactions")
def get_transaction_stats(
    principal: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return transaction_service.get_transaction_stats(db)
