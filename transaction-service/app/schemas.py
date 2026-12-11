from datetime import datetime
from decimal import Decimal
from typing import Generic, List, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from .models import TransactionStatus, TransactionType

T = TypeVar("T")


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class TransferRequest(CamelModel):
    sender_account_number: str = Field(min_length=1)
    receiver_account_number: str = Field(min_length=1)
    amount: Decimal = Field(gt=Decimal("0"))
    description: Optional[str] = None


class OpeningDepositRequest(CamelModel):
    account_number: str = Field(min_length=1)
    amount: Decimal = Field(gt=Decimal("0"))
    description: Optional[str] = None
    idempotency_key: str = Field(min_length=1)


class TransactionResponse(CamelModel):
    id: str
    sender_account_number: str
    receiver_account_number: str
    amount: Decimal
    type: TransactionType
    status: TransactionStatus
    description: Optional[str] = None
    reference_number: Optional[str] = None
    failure_reason: Optional[str] = None
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class AccountTransactionSummaryResponse(CamelModel):
    account_number: str
    total_credited: Decimal
    total_debited: Decimal
    total_transactions: int


class PageResponse(CamelModel, Generic[T]):
    content: List[T]
    number: int
    size: int
    total_elements: int
    total_pages: int
