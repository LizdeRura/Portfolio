import json
import uuid
from decimal import Decimal
from typing import Any, Dict, List, Tuple

from fastapi import HTTPException, status

from app.db import get_connection


def _fmt_money(value: Decimal) -> str:
    return f"{Decimal(value).quantize(Decimal('0.01')):.2f}"


def list_accounts_for_user(user: Dict[str, Any]) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            if user["role"] == "customer":
                cur.execute(
                    """
                    SELECT account_id::text, account_number, user_id::text,
                           TRIM(currency) AS currency, balance, status, created_at
                    FROM accounts
                    WHERE user_id = %s
                    ORDER BY created_at ASC
                    """,
                    (user["user_id"],),
                )
            else:
                cur.execute(
                    """
                    SELECT account_id::text, account_number, user_id::text,
                           TRIM(currency) AS currency, balance, status, created_at
                    FROM accounts
                    ORDER BY account_number ASC
                    """
                )
            rows = cur.fetchall()

    for row in rows:
        row["balance"] = _fmt_money(row["balance"])
    return rows


def get_account_statement(
    account_id: str,
    user: Dict[str, Any],
    limit: int = 20,
    offset: int = 0,
) -> Dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT account_id::text, account_number, user_id::text,
                       TRIM(currency) AS currency, balance, status
                FROM accounts
                WHERE account_id = %s
                """,
                (account_id,),
            )
            account = cur.fetchone()
            if not account:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Account not found",
                )
            if user["role"] == "customer" and account["user_id"] != user["user_id"]:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Customers may only view statements for their own accounts",
                )

            cur.execute(
                """
                SELECT ll.line_id, ll.entry_id::text, je.reference_code,
                       ll.direction, ll.amount, je.description, ll.created_at
                FROM ledger_lines ll
                JOIN journal_entries je ON je.entry_id = ll.entry_id
                WHERE ll.account_id = %s
                ORDER BY ll.created_at DESC, ll.line_id DESC
                LIMIT %s OFFSET %s
                """,
                (account_id, limit, offset),
            )
            items = cur.fetchall()

    for item in items:
        item["amount"] = _fmt_money(item["amount"])

    return {
        "account_id": account["account_id"],
        "account_number": account["account_number"],
        "currency": account["currency"],
        "balance": _fmt_money(account["balance"]),
        "limit": limit,
        "offset": offset,
        "items": items,
    }


def execute_transfer(
    actor: Dict[str, Any],
    idempotency_key: str,
    from_account_id: str,
    to_account_number: str,
    amount: Decimal,
    description: str,
) -> Tuple[Dict[str, Any], bool]:
    """
    Execute an ACID double-entry P2P transfer with deterministic row locking.
    Returns (receipt_dict, was_replayed).
    """
    amount = Decimal(amount).quantize(Decimal("0.01"))

    with get_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                # 1. Check idempotency key first (safe replay on mobile/web retry)
                cur.execute(
                    """
                    SELECT je.entry_id::text, je.idempotency_key::text, je.reference_code,
                           je.description, je.created_at,
                           dr.account_id::text AS from_account_id,
                           cr_acc.account_number AS to_account_number,
                           TRIM(cr_acc.currency) AS currency,
                           dr.amount
                    FROM journal_entries je
                    JOIN ledger_lines dr
                      ON dr.entry_id = je.entry_id AND dr.direction = 'DEBIT'
                    JOIN ledger_lines cr
                      ON cr.entry_id = je.entry_id AND cr.direction = 'CREDIT'
                    JOIN accounts cr_acc
                      ON cr_acc.account_id = cr.account_id
                    WHERE je.idempotency_key = %s
                    """,
                    (idempotency_key,),
                )
                existing = cur.fetchone()
                if existing:
                    return (
                        {
                            "entry_id": existing["entry_id"],
                            "idempotency_key": existing["idempotency_key"],
                            "reference_code": existing["reference_code"],
                            "from_account_id": existing["from_account_id"],
                            "to_account_number": existing["to_account_number"],
                            "amount": _fmt_money(existing["amount"]),
                            "currency": existing["currency"],
                            "description": existing["description"],
                            "replayed": True,
                            "created_at": existing["created_at"],
                        },
                        True,
                    )

                # 2. Resolve destination account_id without lock yet
                cur.execute(
                    """
                    SELECT account_id::text AS account_id
                    FROM accounts
                    WHERE account_number = %s
                    """,
                    (to_account_number,),
                )
                dest_lookup = cur.fetchone()
                if not dest_lookup:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Destination account number not found",
                    )
                to_account_id = dest_lookup["account_id"]

                if str(from_account_id) == str(to_account_id):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Source and destination accounts must be different",
                    )

                # 3. Deterministic row lock in ascending account_id order (deadlock-free)
                cur.execute(
                    """
                    SELECT account_id::text, account_number, user_id::text,
                           TRIM(currency) AS currency, balance, status
                    FROM accounts
                    WHERE account_id IN (%s, %s)
                    ORDER BY account_id ASC
                    FOR UPDATE
                    """,
                    (str(from_account_id), str(to_account_id)),
                )
                locked_rows = cur.fetchall()
                accounts_by_id = {row["account_id"]: row for row in locked_rows}

                src = accounts_by_id.get(str(from_account_id))
                dst = accounts_by_id.get(str(to_account_id))
                if not src or not dst:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Source or destination account not found",
                    )

                # 4. Ownership, currency, freeze status, and balance checks
                if actor["role"] == "customer" and src["user_id"] != actor["user_id"]:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Cannot initiate transfer from another user's account",
                    )

                if src["currency"] != dst["currency"]:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Cross-currency transfers are not supported in v1",
                    )

                if src["status"] != "ACTIVE" or dst["status"] != "ACTIVE":
                    with get_connection() as audit_conn:
                        with audit_conn.transaction():
                            with audit_conn.cursor() as audit_cur:
                                audit_cur.execute(
                                    """
                                    INSERT INTO audit_logs
                                        (actor_id, actor_role, action, resource_type, resource_id, metadata_json)
                                    VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                                    """,
                                    (
                                        actor["user_id"],
                                        actor["role"],
                                        "TRANSFER_BLOCKED_FROZEN",
                                        "account",
                                        src["account_id"] if src["status"] != "ACTIVE" else dst["account_id"],
                                        json.dumps(
                                            {
                                                "from_account_id": src["account_id"],
                                                "to_account_number": dst["account_number"],
                                                "amount": _fmt_money(amount),
                                            }
                                        ),
                                    ),
                                )
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Transfer blocked: source or destination account is FROZEN",
                    )

                if Decimal(src["balance"]) < amount:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Insufficient funds",
                    )

                # 5. Insert journal header + 2 balanced double-entry ledger lines
                entry_id = str(uuid.uuid4())
                reference_code = "TXN-" + entry_id[:8].upper()

                cur.execute(
                    """
                    INSERT INTO journal_entries
                        (entry_id, idempotency_key, reference_code, description, created_by)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING created_at
                    """,
                    (entry_id, idempotency_key, reference_code, description, actor["user_id"]),
                )
                created_at = cur.fetchone()["created_at"]

                cur.execute(
                    """
                    INSERT INTO ledger_lines (entry_id, account_id, direction, amount)
                    VALUES (%s, %s, 'DEBIT', %s),
                           (%s, %s, 'CREDIT', %s)
                    """,
                    (entry_id, src["account_id"], amount, entry_id, dst["account_id"], amount),
                )

                # 6. Update materialized balances atomically
                cur.execute(
                    "UPDATE accounts SET balance = balance - %s WHERE account_id = %s",
                    (amount, src["account_id"]),
                )
                cur.execute(
                    "UPDATE accounts SET balance = balance + %s WHERE account_id = %s",
                    (amount, dst["account_id"]),
                )

                # 7. Append immutable audit log
                cur.execute(
                    """
                    INSERT INTO audit_logs
                        (actor_id, actor_role, action, resource_type, resource_id, metadata_json)
                    VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                    """,
                    (
                        actor["user_id"],
                        actor["role"],
                        "TRANSFER_POSTED",
                        "journal_entry",
                        entry_id,
                        json.dumps(
                            {
                                "reference_code": reference_code,
                                "from_account_id": src["account_id"],
                                "to_account_id": dst["account_id"],
                                "to_account_number": dst["account_number"],
                                "amount": _fmt_money(amount),
                                "currency": src["currency"],
                            }
                        ),
                    ),
                )

    return (
        {
            "entry_id": entry_id,
            "idempotency_key": idempotency_key,
            "reference_code": reference_code,
            "from_account_id": str(from_account_id),
            "to_account_number": to_account_number,
            "amount": _fmt_money(amount),
            "currency": src["currency"],
            "description": description,
            "replayed": False,
            "created_at": created_at,
        },
        False,
    )


def update_account_status(
    actor: Dict[str, Any],
    account_id: str,
    new_status: str,
    reason: str,
) -> Dict[str, Any]:
    with get_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE accounts
                    SET status = %s
                    WHERE account_id = %s
                    RETURNING account_id::text, account_number, user_id::text,
                              TRIM(currency) AS currency, balance, status, created_at
                    """,
                    (new_status, account_id),
                )
                updated = cur.fetchone()
                if not updated:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Account not found",
                    )

                cur.execute(
                    """
                    INSERT INTO audit_logs
                        (actor_id, actor_role, action, resource_type, resource_id, metadata_json)
                    VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                    """,
                    (
                        actor["user_id"],
                        actor["role"],
                        "ACCOUNT_STATUS_CHANGED",
                        "account",
                        account_id,
                        json.dumps({"new_status": new_status, "reason": reason}),
                    ),
                )

    updated["balance"] = _fmt_money(updated["balance"])
    return updated


def list_audit_logs(limit: int = 50) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT audit_id, actor_id::text, actor_role, action,
                       resource_type, resource_id, metadata_json, created_at
                FROM audit_logs
                ORDER BY created_at DESC, audit_id DESC
                LIMIT %s
                """,
                (limit,),
            )
            return cur.fetchall()
