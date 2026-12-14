"""100-Thread Concurrent Double-Spend Benchmark for Core Banking Ledger API.

Usage:
    set PYTHONPATH=backend
    python scripts/concurrency_benchmark.py
"""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import statistics
import time
import uuid

from fastapi.testclient import TestClient

from app.db import get_connection
from app.main import app
from app.seed import seed_demo_data

ALICE_ACC = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
BOB_ACC_NO = "1001000002"
TOTAL_REQUESTS = 100
TRANSFER_AMOUNT = Decimal("100000.00")
ALICE_START = Decimal("1000000.00")
BOB_START = Decimal("5000000.00")


def percentile(sorted_vals, pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = int(round((pct / 100.0) * (len(sorted_vals) - 1)))
    return sorted_vals[idx]


def main() -> None:
    with TestClient(app) as client:
        seed_demo_data()
        with get_connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE accounts SET balance = %s, status = 'ACTIVE' WHERE account_number = '1001000001'",
                        (ALICE_START,),
                    )
                    cur.execute(
                        "UPDATE accounts SET balance = %s, status = 'ACTIVE' WHERE account_number = '1001000002'",
                        (BOB_START,),
                    )

        login = client.post(
            "/api/v1/auth/login",
            json={"email": "alice@demo.bank", "password": "DemoPass123!"},
        )
        login.raise_for_status()
        token = login.json()["access_token"]

        def send_one(_i: int):
            t0 = time.perf_counter()
            resp = client.post(
                "/api/v1/transfers",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Idempotency-Key": str(uuid.uuid4()),
                },
                json={
                    "from_account_id": ALICE_ACC,
                    "to_account_number": BOB_ACC_NO,
                    "amount": f"{TRANSFER_AMOUNT:.2f}",
                    "description": "Concurrency benchmark",
                },
            )
            return resp.status_code, (time.perf_counter() - t0) * 1000.0

        wall_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=20) as pool:
            outcomes = list(pool.map(send_one, range(TOTAL_REQUESTS)))
        wall_sec = time.perf_counter() - wall_start

        codes = [c for c, _ in outcomes]
        latencies = sorted(ms for _, ms in outcomes)

        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT account_number, balance FROM accounts")
                balances = {r["account_number"]: Decimal(r["balance"]) for r in cur.fetchall()}
                cur.execute(
                    """
                    SELECT
                        COALESCE(SUM(CASE WHEN direction = 'DEBIT' THEN amount ELSE 0 END), 0)
                        - COALESCE(SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE 0 END), 0)
                        AS drift
                    FROM ledger_lines
                    """
                )
                drift = Decimal(cur.fetchone()["drift"])

        alice_end = balances["1001000001"]
        bob_end = balances["1001000002"]
        double_spends = 0 if alice_end >= Decimal("0.00") and codes.count(201) == 10 else 1
        throughput = TOTAL_REQUESTS / wall_sec

        print("\n=== 100-Thread Double-Spend Concurrency Benchmark ===")
        print(f"Succeeded (201 Created): {codes.count(201)}")
        print(f"Rejected  (409 Conflict): {codes.count(409)}")
        print(f"Alice Final Balance (IDR): {alice_end:.2f}")
        print(f"Bob   Final Balance (IDR): {bob_end:.2f}")
        print(f"Double-Spend / Negative Balance Count: {double_spends}")
        print(f"Ledger Conservation Drift (DR - CR):   {drift:.2f}")
        print(f"Throughput: {throughput:.1f} req/sec")
        print(
            f"Latency (ms): p50={statistics.median(latencies):.1f} | "
            f"p95={percentile(latencies, 95):.1f} | p99={percentile(latencies, 99):.1f}"
        )


if __name__ == "__main__":
    main()
