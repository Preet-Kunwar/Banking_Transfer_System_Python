from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import AccountResponse, AdminUserAccountResponse, PageResponse
from ..security import AuthenticatedUser, require_admin
from ..services import account_service

router = APIRouter(prefix="/api/v1/admin", tags=["Admin Accounts"])


@router.get("/users", response_model=PageResponse[AdminUserAccountResponse])
def get_all_users(
    search: str = Query(default=""),
    page: int = Query(default=0, ge=0),
    size: int = Query(default=10, ge=1, le=100),
    principal: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return account_service.get_all_users_with_accounts(db, search, page, size)


@router.get("/accounts", response_model=PageResponse[AccountResponse])
def get_all_accounts(
    page: int = Query(default=0, ge=0),
    size: int = Query(default=10, ge=1, le=100),
    principal: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return account_service.get_all_accounts(db, page, size)


@router.get("/stats/accounts")
def get_account_stats(
    principal: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return account_service.get_account_stats(db)


@router.put("/accounts/{account_number}/block")
def admin_block_account(
    account_number: str,
    principal: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    account_service.block_account(db, account_number)
    return {"message": "Account blocked successfully."}


@router.put("/accounts/{account_number}/activate")
def admin_activate_account(
    account_number: str,
    principal: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    account_service.activate_account(db, account_number)
    return {"message": "Account activated successfully."}
