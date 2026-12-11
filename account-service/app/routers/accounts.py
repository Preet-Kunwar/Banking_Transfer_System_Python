from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import AccountContactResponse, AccountResponse, CreateAccountRequest
from ..security import (
    AuthenticatedUser,
    enforce_account_ownership,
    get_current_user,
    require_internal,
    require_internal_or_admin,
)
from ..services import account_service

router = APIRouter(prefix="/api/v1/accounts", tags=["Accounts"])


@router.post("", response_model=AccountResponse, status_code=201)
def create_account(
    request: CreateAccountRequest,
    principal: AuthenticatedUser = Depends(require_internal_or_admin),
    db: Session = Depends(get_db),
):
    return account_service.create_account(db, request)


@router.get("/me", response_model=AccountResponse)
def get_my_account(
    principal: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return account_service.get_account_by_user_or_number(db, principal.user_id, principal.account_number)


@router.get("/internal/{account_number}/contact", response_model=AccountContactResponse)
def get_account_contact(
    account_number: str,
    principal: AuthenticatedUser = Depends(require_internal),
    db: Session = Depends(get_db),
):
    return account_service.get_account_contact(db, account_number)


@router.get("/internal/{account_number}", response_model=AccountResponse)
def get_account_internal(
    account_number: str,
    principal: AuthenticatedUser = Depends(require_internal),
    db: Session = Depends(get_db),
):
    return account_service.get_account(db, account_number)


@router.get("/{account_number}", response_model=AccountResponse)
def get_account(
    account_number: str,
    principal: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_account_ownership(account_number, principal)
    return account_service.get_account(db, account_number)


@router.get("/{account_number}/balance")
def get_balance(
    account_number: str,
    principal: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_account_ownership(account_number, principal)
    return account_service.get_balance(db, account_number)


@router.put("/{account_number}/block")
def block_account(
    account_number: str,
    principal: AuthenticatedUser = Depends(require_internal_or_admin),
    db: Session = Depends(get_db),
):
    account_service.block_account(db, account_number)
    return "Account blocked successfully"


@router.put("/{account_number}/activate")
def activate_account(
    account_number: str,
    principal: AuthenticatedUser = Depends(require_internal_or_admin),
    db: Session = Depends(get_db),
):
    account_service.activate_account(db, account_number)
    return "Account activated successfully"


@router.put("/{account_number}/deduct")
def deduct_balance(
    account_number: str,
    amount: Decimal = Query(...),
    principal: AuthenticatedUser = Depends(require_internal),
    db: Session = Depends(get_db),
):
    account_service.deduct_balance(db, account_number, amount)
    return "Balance deducted successfully"


@router.put("/{account_number}/credit")
def credit_balance(
    account_number: str,
    amount: Decimal = Query(...),
    principal: AuthenticatedUser = Depends(require_internal),
    db: Session = Depends(get_db),
):
    account_service.credit_balance(db, account_number, amount)
    return "Balance credited successfully"
