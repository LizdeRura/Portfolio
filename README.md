<p align="center">
  <img src="./assets/portfolio_banner.jpg" alt="Digital Banking Ecosystem Portfolio Banner" width="100%" />
</p>

<h1 align="center">Digital Banking Ecosystem — Engineering Portfolio</h1>

<p align="center">
  <strong>Dehleezto (Liz) Bendang</strong> · Software Engineer (Core Banking Systems, Backend, Full-Stack & Android)<br/>
  <a href="https://www.linkedin.com/in/dehleezto-lawanangkara-safrudin-bendang-0327672a2/">LinkedIn</a> ·
  <a href="mailto:dehleezsafrudin@gmail.com">Email</a> ·
  <a href="https://repository.ub.ac.id/id/eprint/239185/">J-PTIIK Publication</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Overall_Build-30%25_Complete-10B981?style=for-the-badge" alt="Build Progress 30%" />
  <img src="https://img.shields.io/badge/Core_Ledger_Tests-7%2F7_Passing-10B981?style=for-the-badge" alt="7/7 Tests Passing" />
  <img src="https://img.shields.io/badge/Double--Spend_Drift-0.00_IDR-0EA5E9?style=for-the-badge" alt="0.00 IDR Drift" />
  <img src="https://img.shields.io/badge/Stack-FastAPI_%7C_PostgreSQL_16_%7C_React_%7C_Kotlin_%7C_Docker-1E293B?style=for-the-badge" alt="Tech Stack" />
</p>

> **30-Second Preview:** A clean-room, multi-channel **Digital Banking Ecosystem** (Core IDR Ledger API, React/TypeScript Web Banking Portal, Native Kotlin Android App, and Docker Ops/DR Stack) built to demonstrate production financial integrity, ACID concurrency control, RBAC security, and disaster recovery—since my commercial industrial automation and enterprise ERP/SQL work is under NDA.

## Build Progress & Concurrency Proof (30% Toward Final Release)

<p align="center">
  <img src="./assets/benchmark_and_progress.png" alt="Ecosystem Build Progress and 100-Thread Benchmark Chart" width="100%" />
</p>

| Module / Milestone | Sprint Day | Progress | Status | Key Verification Signal |
| :--- | :---: | :---: | :---: | :--- |
| **[`core-banking-ledger-api`](./core-banking-ledger-api)** *(Backend + SQL + Tests)* | Day 1 | **100%** | ✅ Done | `7/7 pytest` passed · `139–156 req/s` · `0` double-spend · `0.00 IDR` drift |
| **Web Banking Portal** *(React + TypeScript + CI)* | Day 2 | **0%** | 🔜 Next | Role Switcher (`customer`/`maker`/`auditor`), `EXPLAIN ANALYZE`, GitHub Actions CI |
| **Native Android App** *(Kotlin + Jetpack Compose)* | Day 3 | **0%** | ⏳ Planned | Live API sync with Web Portal, `BigDecimal`, `EncryptedSharedPreferences` |
| **Banking Ops & DR Stack** *(Traefik + Grafana + Backup)* | Day 3 | **0%** | ⏳ Planned | AES-256 encrypted `pg_dump`/restore canary verified in CI, RPO/RTO runbook |
| **OSS PR & Cross-Channel UAT** | Day 4 | **0%** | ⏳ Planned | 1 external OSS PR + fresh-clone end-to-end UAT sign-off |
| **Overall Ecosystem Progress** | **Day 1 / 4** | **30%** | 🚧 In Progress | Core financial engine, schema, security controls & benchmark complete |

## System Architecture

```mermaid
flowchart LR
    AND["Android Banking App<br/>(Kotlin, Jetpack Compose)"] -->|"REST + JWT + Idempotency-Key"| API["Core Banking Ledger API<br/>(FastAPI, Decimal, RBAC)"]
    WEB["Web Banking Portal<br/>(React, TypeScript)"] -->|"REST + JWT + Idempotency-Key"| API
    API -->|"ACID Tx + FOR UPDATE<br/>+ Immutability Triggers"| DB[("PostgreSQL 16<br/>Double-Entry IDR Ledger")]
    API -->|"GET /metrics"| OPS["Prometheus + Grafana<br/>& Encrypted DR Stack"]
```

## What Works Right Now (`core-banking-ledger-api`)

- **Double-Entry IDR Accounting:** Exact fixed-point `NUMERIC(18, 2)` and Python `Decimal` (JSON floats rejected). Every transfer posts 1 `journal_entries` header + 2 balanced `DEBIT`/`CREDIT` lines.
- **Deadlock-Free Concurrency Control:** Deterministic `SELECT ... FOR UPDATE ORDER BY account_id ASC` prevents overdrafts and circular deadlocks under 100 concurrent transfer requests.
- **Retry-Safe Transfers:** Client-generated UUID `Idempotency-Key` returns `201 Created` on first write and `200 OK` (`replayed: true`) on retries—zero double-charging on unstable networks.
- **Compliance & Security:** `bcrypt` + HS256 JWT, RBAC (`customer`, `maker`, `auditor`), Fernet PII encryption at rest (`encrypted_national_id`), and PostgreSQL triggers blocking `UPDATE`/`DELETE` on `ledger_lines` and `audit_logs`.

## Quickstart (Run Locally in 1 Command)

```bash
git clone https://github.com/LizdeRura/Portfolio.git
cd Portfolio/core-banking-ledger-api
docker compose up --build
```

- **Interactive Swagger UI:** `http://localhost:8000/docs`
- **Health & Metrics:** `http://localhost:8000/health` · `http://localhost:8000/metrics`
- **Run Full Verification Suite (`pytest` + 100-Thread Benchmark):**
  ```bash
  pytest -v tests/
  python scripts/concurrency_benchmark.py
  ```

## Repository Structure

```text
Portfolio/
├── assets/                          # README banner & verified benchmark/progress charts
├── core-banking-ledger-api/         # ✅ Day 1 Done — FastAPI + PostgreSQL 16 Core Ledger (Web Portal Day 2)
│   ├── backend/                     # Auth, RBAC, Fernet PII, ACID transfer engine, seed script
│   ├── db/init.sql                  # Double-entry schema, composite indexes, immutability triggers
│   ├── tests/                       # 7/7 automated integrity, RBAC, security & concurrency tests
│   ├── scripts/                     # 100-thread double-spend benchmark
│   └── docs/                        # End-to-end SDLC System Design Doc (BRD → UAT → Deployment)
├── mobile-banking-android/          # ⏳ Day 3 — Native Kotlin Jetpack Compose banking client
└── banking-ops-dr-stack/            # ⏳ Day 3 — Traefik, Prometheus/Grafana & encrypted DR stack
```
