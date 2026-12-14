import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, List

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from app.db import close_pool, get_connection, init_pool
from app.ledger_service import (
    execute_transfer,
    get_account_statement,
    list_accounts_for_user,
    list_audit_logs,
    update_account_status,
)
from app.schemas import (
    AccountOut,
    AccountStatusUpdateRequest,
    AuditLogOut,
    LoginRequest,
    LoginResponse,
    StatementResponse,
    TransferReceiptOut,
    TransferRequest,
)
from app.security import create_access_token, get_current_user, require_roles, verify_password

_METRICS = {
    "transfers_created_total": 0,
    "transfers_replayed_total": 0,
    "transfers_rejected_total": 0,
    "transfer_latency_ms_sum": 0.0,
}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_pool()
    try:
        yield
    finally:
        close_pool()


app = FastAPI(
    title="Core Banking Ledger API",
    version="1.0.0",
    description="Clean-room double-entry core banking backend (IDR) with ACID row locking & idempotency.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> Dict[str, str]:
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return {"status": "ok", "database": "connected"}
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        )


@app.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics() -> str:
    lines = [
        "# HELP banking_transfers_created_total Total newly posted transfers",
        "# TYPE banking_transfers_created_total counter",
        f"banking_transfers_created_total {_METRICS['transfers_created_total']}",
        "# HELP banking_transfers_replayed_total Total idempotent transfer replays",
        "# TYPE banking_transfers_replayed_total counter",
        f"banking_transfers_replayed_total {_METRICS['transfers_replayed_total']}",
        "# HELP banking_transfers_rejected_total Total rejected transfers",
        "# TYPE banking_transfers_rejected_total counter",
        f"banking_transfers_rejected_total {_METRICS['transfers_rejected_total']}",
        "# HELP banking_transfer_latency_ms_sum Cumulative transfer latency in ms",
        "# TYPE banking_transfer_latency_ms_sum counter",
        f"banking_transfer_latency_ms_sum {_METRICS['transfer_latency_ms_sum']:.2f}",
    ]
    return "\n".join(lines) + "\n"


@app.post("/api/v1/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest) -> Dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT user_id::text, email, password_hash, role
                FROM users
                WHERE LOWER(email) = LOWER(%s)
                """,
                (payload.email.strip(),),
            )
            user = cur.fetchone()

    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_access_token(
        user_id=user["user_id"],
        email=user["email"],
        role=user["role"],
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": user["role"],
        "user_id": user["user_id"],
        "email": user["email"],
    }


@app.get("/api/v1/accounts", response_model=List[AccountOut])
def get_accounts(
    user: Dict[str, Any] = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    return list_accounts_for_user(user)


@app.get("/api/v1/accounts/{account_id}/statement", response_model=StatementResponse)
def get_statement(
    account_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: Dict[str, Any] = Depends(require_roles(("customer", "auditor"))),
) -> Dict[str, Any]:
    return get_account_statement(account_id=account_id, user=user, limit=limit, offset=offset)


@app.post("/api/v1/transfers", response_model=TransferReceiptOut)
def create_transfer(
    payload: TransferRequest,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    user: Dict[str, Any] = Depends(require_roles(("customer",))),
) -> Dict[str, Any]:
    try:
        normalized_key = str(uuid.UUID(idempotency_key))
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header must be a valid UUID",
        )

    started = time.perf_counter()
    try:
        receipt, replayed = execute_transfer(
            actor=user,
            idempotency_key=normalized_key,
            from_account_id=str(payload.from_account_id),
            to_account_number=payload.to_account_number,
            amount=payload.amount,
            description=payload.description,
        )
    except HTTPException:
        _METRICS["transfers_rejected_total"] += 1
        raise

    elapsed_ms = (time.perf_counter() - started) * 1000.0
    _METRICS["transfer_latency_ms_sum"] += elapsed_ms
    if replayed:
        _METRICS["transfers_replayed_total"] += 1
        response.status_code = status.HTTP_200_OK
    else:
        _METRICS["transfers_created_total"] += 1
        response.status_code = status.HTTP_201_CREATED
    return receipt


@app.patch("/api/v1/accounts/{account_id}/status", response_model=AccountOut)
def patch_account_status(
    account_id: str,
    payload: AccountStatusUpdateRequest,
    user: Dict[str, Any] = Depends(require_roles(("maker",))),
) -> Dict[str, Any]:
    return update_account_status(
        actor=user,
        account_id=account_id,
        new_status=payload.status,
        reason=payload.reason,
    )


@app.get("/api/v1/audit-logs", response_model=List[AuditLogOut])
def get_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _user: Dict[str, Any] = Depends(require_roles(("auditor",))),
) -> List[Dict[str, Any]]:
    return list_audit_logs(limit=limit)
