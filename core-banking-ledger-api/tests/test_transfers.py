from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import uuid

from app.db import get_connection
from tests.conftest import auth_headers

ALICE_ACC = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
BOB_ACC_NO = "1001000002"


def test_tc01_standard_double_entry_transfer(client):
    headers = auth_headers(client, "alice@demo.bank")
    headers["Idempotency-Key"] = str(uuid.uuid4())

    resp = client.post(
        "/api/v1/transfers",
        headers=headers,
        json={
            "from_account_id": ALICE_ACC,
            "to_account_number": BOB_ACC_NO,
            "amount": "250000.00",
            "description": "TC-01 P2P IDR transfer",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["amount"] == "250000.00"
    assert data["currency"] == "IDR"
    assert data["replayed"] is False

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT direction, amount FROM ledger_lines WHERE entry_id = %s",
                (data["entry_id"],),
            )
            lines = cur.fetchall()
            assert len(lines) == 2
            debits = sum(Decimal(r["amount"]) for r in lines if r["direction"] == "DEBIT")
            credits = sum(Decimal(r["amount"]) for r in lines if r["direction"] == "CREDIT")
            assert debits == credits == Decimal("250000.00")


def test_tc02_idempotent_retry_returns_original_receipt(client):
    key = str(uuid.uuid4())
    headers = auth_headers(client, "alice@demo.bank")
    headers["Idempotency-Key"] = key
    body = {
        "from_account_id": ALICE_ACC,
        "to_account_number": BOB_ACC_NO,
        "amount": "100000.00",
        "description": "TC-02 idempotent retry",
    }

    first = client.post("/api/v1/transfers", headers=headers, json=body)
    second = client.post("/api/v1/transfers", headers=headers, json=body)

    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["entry_id"] == second.json()["entry_id"]
    assert second.json()["replayed"] is True

    accounts = client.get("/api/v1/accounts", headers=auth_headers(client, "alice@demo.bank")).json()
    assert accounts[0]["balance"] == "9900000.00"


def test_tc03_insufficient_funds_returns_409(client):
    headers = auth_headers(client, "alice@demo.bank")
    headers["Idempotency-Key"] = str(uuid.uuid4())

    resp = client.post(
        "/api/v1/transfers",
        headers=headers,
        json={
            "from_account_id": ALICE_ACC,
            "to_account_number": BOB_ACC_NO,
            "amount": "99999999.00",
            "description": "TC-03 overdraft attempt",
        },
    )
    assert resp.status_code == 409


def test_tc04_frozen_account_blocks_transfer(client):
    maker_headers = auth_headers(client, "maker@demo.bank")
    freeze = client.patch(
        f"/api/v1/accounts/{ALICE_ACC}/status",
        headers=maker_headers,
        json={"status": "FROZEN", "reason": "Suspicious velocity alert"},
    )
    assert freeze.status_code == 200
    assert freeze.json()["status"] == "FROZEN"

    alice_headers = auth_headers(client, "alice@demo.bank")
    alice_headers["Idempotency-Key"] = str(uuid.uuid4())
    resp = client.post(
        "/api/v1/transfers",
        headers=alice_headers,
        json={
            "from_account_id": ALICE_ACC,
            "to_account_number": BOB_ACC_NO,
            "amount": "50000.00",
            "description": "TC-04 frozen transfer attempt",
        },
    )
    assert resp.status_code == 409


def test_tc07_100_thread_concurrent_double_spend_prevention(client):
    # Set Alice to exactly 1,000,000.00 IDR and fire 100 concurrent 100,000.00 IDR transfers
    with get_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE accounts SET balance = 1000000.00 WHERE account_number = '1001000001'"
                )
                cur.execute(
                    "UPDATE accounts SET balance = 5000000.00 WHERE account_number = '1001000002'"
                )

    base_headers = auth_headers(client, "alice@demo.bank")

    def fire_one(_idx: int) -> int:
        hdrs = dict(base_headers)
        hdrs["Idempotency-Key"] = str(uuid.uuid4())
        r = client.post(
            "/api/v1/transfers",
            headers=hdrs,
            json={
                "from_account_id": ALICE_ACC,
                "to_account_number": BOB_ACC_NO,
                "amount": "100000.00",
                "description": "TC-07 concurrent stress",
            },
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(fire_one, range(100)))

    assert results.count(201) == 10
    assert results.count(409) == 90

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT account_number, balance FROM accounts")
            balances = {r["account_number"]: Decimal(r["balance"]) for r in cur.fetchall()}
            assert balances["1001000001"] == Decimal("0.00")
            assert balances["1001000002"] == Decimal("6000000.00")
