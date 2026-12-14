# Core Banking Ledger API (`core-banking-ledger-api`)

Clean-room double-entry core banking backend in **Python (FastAPI) + PostgreSQL 16** using exact fixed-point `IDR` accounting (`NUMERIC(18, 2)` / Python `Decimal`), deterministic `ORDER BY account_id FOR UPDATE` row locking, `Idempotency-Key` deduplication, JWT RBAC (`customer`, `maker`, `auditor`), Fernet PII encryption at rest, and database-enforced immutable ledger & audit logs.

> **NDA Notice:** Clean-room portfolio project with synthetic accounts and simulated `IDR` currency units. Contains zero proprietary code or client data.

## Quickstart (Docker — Recommended)

```bash
docker compose up --build
```

- Swagger UI / OpenAPI: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`
- Prometheus Metrics: `http://localhost:8000/metrics`

## Local Development (Python 3.9+)

```bash
# 1. Start PostgreSQL 16 only
docker compose up -d postgres

# 2. Create virtual environment & install deps
python -m venv .venv
.venv\Scripts\activate        # Windows PowerShell/CMD
pip install -r backend/requirements.txt

# 3. Seed demo IDR accounts
set DATABASE_URL=postgresql://bank_user:bank_dev_password@localhost:5432/core_ledger
python -m app.seed             # run inside backend/

# 4. Run API locally
uvicorn app.main:app --reload --port 8000
```

## Synthetic Demo Accounts

| Email | Password | Role | Account Number | Seed Balance (IDR) |
| :--- | :--- | :--- | :--- | :--- |
| `alice@demo.bank` | `DemoPass123!` | `customer` | `1001000001` | `10,000,000.00` |
| `bob@demo.bank` | `DemoPass123!` | `customer` | `1001000002` | `5,000,000.00` |
| `maker@demo.bank` | `DemoPass123!` | `maker` | — | — |
| `auditor@demo.bank` | `DemoPass123!` | `auditor` | — | — |

## Running Financial Integrity Tests & 100-Thread Benchmark

```bash
# From repo root with PostgreSQL running:
set PYTHONPATH=backend
pytest -v tests/
python scripts/concurrency_benchmark.py
```

## Concurrency Benchmark Results (Fill After Local Run)

| Metric | Protocol | Measured Result |
| :--- | :--- | :--- |
| Concurrent Transfer Workers | 100 concurrent `POST /api/v1/transfers` | *Run `scripts/concurrency_benchmark.py`* |
| Double-Spend / Negative Balance Count | Must equal `0` | *Pending local run* |
| Ledger Conservation Drift (`SUM(DR) - SUM(CR)`) | Must equal `0.00` | *Pending local run* |
| Throughput & p95/p99 Latency | `tx/sec` & `ms` | *Pending local run* |

See `docs/SYSTEM_DESIGN_AND_SDLC_PLAN.md` for full BRD, FRD, ADRs, sequence diagrams, and UAT sign-off matrix.
