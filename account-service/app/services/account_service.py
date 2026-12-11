import logging
import math
import secrets
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..exceptions import ApiException
from ..models import Account, AccountStatus, AccountType, Role, User
from ..schemas import (
    AccountContactResponse,
    AccountResponse,
    AdminUserAccountResponse,
    CreateAccountRequest,
    PageResponse,
)

logger = logging.getLogger("account-service.account")


def generate_account_number(db: Session) -> str:
    while True:
        number = f"{secrets.randbelow(1_000_000_000_000):012d}"
        exists = db.query(Account.id).filter(Account.account_number == number).first()
        if not exists:
            return number


def create_account(db: Session, request: CreateAccountRequest) -> AccountResponse:
    email = request.email.strip().lower()
    if db.query(Account.id).filter(Account.email == email).first():
        raise ApiException(409, f"Account already exists for email: {request.email}")

    account = _build_account(
        db=db,
        user_id=None,
        holder_name=request.account_holder_name.strip(),
        email=email,
        phone=request.phone.strip() if request.phone else "N/A",
        account_type=request.account_type,
        initial_deposit=request.initial_deposit,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    logger.info("Account created: %s", account.account_number)
    return AccountResponse.model_validate(account)


def create_account_for_user(
    db: Session,
    user: User,
    initial_deposit: Decimal,
    account_type: Optional[AccountType],
    phone: Optional[str],
) -> Account:
    effective_type = account_type or AccountType.SAVINGS
    effective_phone = phone.strip() if phone and phone.strip() else "N/A"
    account = _build_account(
        db=db,
        user_id=user.id,
        holder_name=user.full_name,
        email=user.email,
        phone=effective_phone,
        account_type=effective_type,
        initial_deposit=initial_deposit,
    )
    db.add(account)
    db.flush()
    logger.info("Bank account %s created for user %s", account.account_number, user.username)
    return account


def _build_account(
    db: Session,
    user_id: Optional[str],
    holder_name: str,
    email: str,
    phone: str,
    account_type: AccountType,
    initial_deposit: Decimal,
) -> Account:
    limit = Decimal("100000.00") if account_type == AccountType.SAVINGS else Decimal("500000.00")
    return Account(
        account_number=generate_account_number(db),
        user_id=user_id,
        account_holder_name=holder_name,
        email=email,
        phone=phone,
        account_type=account_type,
        status=AccountStatus.ACTIVE,
        balance=initial_deposit,
        daily_transaction_limit=limit,
    )


def find_account(db: Session, account_number: str, for_update: bool = False) -> Account:
    q = db.query(Account).filter(Account.account_number == account_number)
    if for_update:
        q = q.with_for_update()
    account = q.first()
    if not account:
        raise ApiException(404, f"Account does not exist: {account_number}")
    return account


def get_account(db: Session, account_number: str) -> AccountResponse:
    return AccountResponse.model_validate(find_account(db, account_number))


def get_account_by_user_or_number(db: Session, user_id: Optional[str], account_number: Optional[str]) -> AccountResponse:
    if account_number and account_number.strip():
        return AccountResponse.model_validate(find_account(db, account_number.strip()))
    account = db.query(Account).filter(Account.user_id == user_id).first()
    if not account:
        raise ApiException(404, "No bank account found for current user.")
    return AccountResponse.model_validate(account)


def get_balance(db: Session, account_number: str) -> Decimal:
    return find_account(db, account_number).balance


def get_account_contact(db: Session, account_number: str) -> AccountContactResponse:
    account = find_account(db, account_number)
    return AccountContactResponse(
        account_number=account.account_number,
        account_holder_name=account.account_holder_name,
        email=account.email,
    )


def block_account(db: Session, account_number: str) -> None:
    account = find_account(db, account_number, for_update=True)
    account.status = AccountStatus.BLOCKED
    db.commit()
    logger.info("Account blocked: %s", account_number)


def suspend_account(db: Session, account_number: str) -> None:
    account = find_account(db, account_number, for_update=True)
    account.status = AccountStatus.SUSPENDED
    db.commit()
    logger.info("Account suspended: %s", account_number)


def activate_account(db: Session, account_number: str) -> None:
    account = find_account(db, account_number, for_update=True)
    if account.status in (AccountStatus.SUSPENDED, AccountStatus.BLOCKED):
        account.status = AccountStatus.ACTIVE
        db.commit()
        logger.info("Account activated: %s", account_number)


def deduct_balance(db: Session, account_number: str, amount: Decimal) -> None:
    if amount is None or amount <= Decimal("0"):
        raise ApiException(400, "Transfer amount must be greater than zero.")
    account = find_account(db, account_number, for_update=True)
    if account.status != AccountStatus.ACTIVE:
        raise ApiException(400, f"Your account is currently {account.status.value} and cannot initiate transfers.")
    if Decimal(account.balance) < amount:
        raise ApiException(400, "Insufficient account balance.")
    account.balance = Decimal(account.balance) - amount
    db.commit()
    logger.info("Deducted %s from %s. New balance: %s", amount, account_number, account.balance)


def credit_balance(db: Session, account_number: str, amount: Decimal) -> None:
    if amount is None or amount <= Decimal("0"):
        raise ApiException(400, "Credit amount must be greater than zero.")
    account = find_account(db, account_number, for_update=True)
    account.balance = Decimal(account.balance) + amount
    db.commit()
    logger.info("Credited %s to %s. New balance: %s", amount, account_number, account.balance)


def get_all_users_with_accounts(
    db: Session, search: str, page: int, size: int
) -> PageResponse[AdminUserAccountResponse]:
    query = db.query(User)
    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        query = query.filter(
            or_(
                func.lower(User.full_name).like(term),
                func.lower(User.username).like(term),
                func.lower(User.email).like(term),
                func.lower(func.coalesce(User.account_number, "")).like(term),
            )
        )
    total = query.count()
    users = query.order_by(User.created_at.desc()).offset(page * size).limit(size).all()
    acct_nums = [u.account_number for u in users if u.account_number]
    accounts_map = {}
    if acct_nums:
        for acct in db.query(Account).filter(Account.account_number.in_(acct_nums)).all():
            accounts_map[acct.account_number] = acct

    rows = []
    for u in users:
        acct = accounts_map.get(u.account_number) if u.account_number else None
        rows.append(
            AdminUserAccountResponse(
                user_id=u.id,
                full_name=u.full_name,
                username=u.username,
                email=u.email,
                role=u.role,
                enabled=u.enabled,
                account_number=u.account_number,
                account_type=acct.account_type if acct else None,
                account_status=acct.status if acct else None,
                balance=acct.balance if acct else None,
                created_at=u.created_at,
            )
        )

    total_pages = math.ceil(total / size) if size > 0 else 0
    return PageResponse(
        content=rows,
        number=page,
        size=size,
        total_elements=total,
        total_pages=total_pages,
    )


def get_all_accounts(db: Session, page: int, size: int) -> PageResponse[AccountResponse]:
    total = db.query(Account).count()
    accounts = db.query(Account).order_by(Account.created_at.desc()).offset(page * size).limit(size).all()
    total_pages = math.ceil(total / size) if size > 0 else 0
    return PageResponse(
        content=[AccountResponse.model_validate(a) for a in accounts],
        number=page,
        size=size,
        total_elements=total,
        total_pages=total_pages,
    )


def get_account_stats(db: Session) -> dict:
    return {
        "totalUsers": db.query(User).count(),
        "totalRegularUsers": db.query(User).filter(User.role == Role.USER).count(),
        "totalAdmins": db.query(User).filter(User.role == Role.ADMIN).count(),
        "totalAccounts": db.query(Account).count(),
    }
