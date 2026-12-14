from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    user_id: str
    email: str


class AccountOut(BaseModel):
    account_id: str
    account_number: str
    user_id: str
    currency: str
    balance: str
    status: str
    created_at: datetime


class StatementItemOut(BaseModel):
    line_id: int
    entry_id: str
    reference_code: str
    direction: str
    amount: str
    description: str
    created_at: datetime


class StatementResponse(BaseModel):
    account_id: str
    account_number: str
    currency: str
    balance: str
    limit: int
    offset: int
    items: List[StatementItemOut]


class TransferRequest(BaseModel):
    from_account_id: UUID
    to_account_number: str = Field(..., min_length=4, max_length=32)
    amount: Decimal
    description: str = Field(default="P2P Transfer", max_length=200)

    @field_validator("amount", mode="before")
    @classmethod
    def reject_float_and_validate_decimal(cls, value: Any) -> Decimal:
        if isinstance(value, float):
            raise ValueError("Floating-point amounts are forbidden; pass a string or Decimal")
        try:
            dec = Decimal(str(value))
        except (InvalidOperation, TypeError):
            raise ValueError("Amount must be a valid decimal number")
        if dec <= Decimal("0.00"):
            raise ValueError("Transfer amount must be strictly greater than 0.00")
        if dec.quantize(Decimal("0.01")) != dec:
            raise ValueError("Amount supports at most 2 decimal places")
        return dec.quantize(Decimal("0.01"))


class TransferReceiptOut(BaseModel):
    entry_id: str
    idempotency_key: str
    reference_code: str
    from_account_id: str
    to_account_number: str
    amount: str
    currency: str
    description: str
    replayed: bool
    created_at: datetime


class AccountStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(ACTIVE|FROZEN)$")
    reason: str = Field(..., min_length=3, max_length=200)


class AuditLogOut(BaseModel):
    audit_id: int
    actor_id: str
    actor_role: str
    action: str
    resource_type: str
    resource_id: str
    metadata_json: Dict[str, Any]
    created_at: datetime
