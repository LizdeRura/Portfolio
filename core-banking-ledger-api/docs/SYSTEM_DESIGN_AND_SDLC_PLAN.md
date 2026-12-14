# System Design & End-to-End SDLC Plan: Digital Banking Ecosystem

**Document Type:** Clean-Room Engineering Design Doc (BRD → Architecture → SIT/UAT → Deployment)  
**Ecosystem:** `core-banking-ledger-api` (Backend + Web Portal) · `mobile-banking-android` (Kotlin) · `banking-ops-dr-stack` (Infra & DR)  
**Author:** Dehleezto (Liz) Bendang  
**Date:** December 14, 2026  
**Status:** v1.0 — Banking & Finance Portfolio Baseline (4-Day Sprint)

> **NDA & Clean-Room Notice:** This multi-channel banking ecosystem is an original, clean-room engineering implementation using synthetic accounts and simulated currency units. It contains zero proprietary code, client data, or internal schemas from prior employers.

## 1. Executive Summary & Product Definition

Modern retail and digital banks operate as **multi-channel financial systems** where web portals and mobile apps share a single, strongly consistent core ledger. A banking hiring manager does not care about a simple CRUD app that adds and subtracts a single `balance` column—they test whether you understand **double-entry accounting, ACID concurrency control, idempotent retries on flaky mobile networks, role-based access control (RBAC), immutable audit trails, and tested disaster recovery**.

This 3-repository ecosystem delivers a complete, running Digital Banking platform:
1. **`core-banking-ledger-api` (Backend + Web Account Portal):** A FastAPI + PostgreSQL double-entry core ledger with row-level locking (`SELECT ... FOR UPDATE`), `Idempotency-Key` protection, PII encryption, immutable SQL audit logs, and a React + TypeScript Web Banking Portal.
2. **`mobile-banking-android` (Native Android Banking App):** A Kotlin (Jetpack Compose + MVVM + Retrofit) mobile client consuming the exact same REST API—allowing a user to log in, view balances/statements, and execute P2P transfers with client-generated UUID idempotency keys that sync instantly to the Web Portal.
3. **`banking-ops-dr-stack` (Infrastructure, Observability & DR):** A Docker Compose production-style deployment stack with Traefik TLS, Prometheus/Grafana monitoring, and automated encrypted backup/restore verified in GitHub Actions CI.

## 2. Phase 1: Requirement Assessment (BRD & FRD)

### 2.1 Stakeholder Personas

| Persona | Primary Goal | Channel & Interaction |
| :--- | :--- | :--- |
| **Retail Customer** | Check balances, review statements, and send P2P transfers safely without double-charging | Native Android App (Kotlin) and Web Banking Portal (React/TS) |
| **Bank Operations / Maker** | Onboard/freeze accounts and review flagged high-value transactions | Web Banking Admin View (RBAC-scoped) |
| **Compliance Auditor / Checker** | Verify every balance movement and inspect tamper-proof audit logs | Web Audit Portal (Read-only, redacted PII) |
| **Platform / SRE Engineer** | Guarantee zero-data-loss backups, service uptime, and rapid disaster recovery | Docker Ops Stack, Grafana, DR Runbook, CI/CD |

### 2.2 Functional Requirements

| ID | Requirement | Acceptance Criteria | Channel |
| :--- | :--- | :--- | :--- |
| **FR-01** | **Account Registration & JWT Auth** | Users authenticate via `POST /api/v1/auth/login` receiving signed JWTs scoped by role (`customer`, `maker`, `auditor`). Protected endpoints reject missing/invalid tokens (`401`) and wrong roles (`403`). | Backend, Web, Android |
| **FR-02** | **Double-Entry Ledger Accounting** | Every fund movement creates one `journal_entries` header and balanced `ledger_lines` (total debits == total credits) using exact fixed-point `NUMERIC(18, 2)`—never floating-point. | Backend + PostgreSQL |
| **FR-03** | **ACID P2P Transfers & Double-Spend Prevention** | `POST /api/v1/transfers` locks source and destination accounts in deterministic `account_id` order (`SELECT ... FOR UPDATE`), verifies sufficient funds (`>= amount`), posts balanced ledger lines, and updates balances atomically. | Backend, Web, Android |
| **FR-04** | **Idempotent Mobile & Web Retries** | Every transfer requires an `Idempotency-Key` (UUID) header. Repeating the same key (e.g., after a 4G/5G timeout) returns the original transaction receipt without debiting twice. | Backend, Web, Android |
| **FR-05** | **Cross-Channel Account Sync** | A transfer initiated on the Kotlin Android app is immediately visible in account balance, transaction history, and audit trail on the React Web Portal (and vice versa). | Web + Android |
| **FR-06** | **PII Encryption & Immutable Audit Trail** | Sensitive customer identity fields (national ID / phone) are encrypted at the application layer (Fernet/AES-GCM) before DB storage. PostgreSQL triggers block `UPDATE` and `DELETE` on `audit_logs` and `ledger_lines`. | Backend + PostgreSQL |
| **FR-07** | **Maker-Checker / Account Freeze Control** | `maker` role can freeze/unfreeze suspicious accounts; transfers to/from frozen accounts return `409 Conflict` and log an audit event. | Backend + Web |
| **FR-08** | **Native Android Client Capabilities** | Kotlin app supports login with `EncryptedSharedPreferences` token storage, live balance & statement list, P2P transfer screen with UUID idempotency key generation, and offline/retry error handling. | Android (Kotlin) |
| **FR-09** | **Automated Encrypted Backup & DR** | Scheduled/scripted `pg_dump` + gzip + AES-256 encryption + `.sha256` verification + tested restore script verified in GitHub Actions CI. | Ops Stack |

### 2.3 Non-Functional Requirements

| ID | Category | Target Specification | Verification Method |
| :--- | :--- | :--- | :--- |
| **NFR-01** | **Concurrency & Financial Integrity** | Under 100 concurrent transfer requests from a single funded account, final balance never goes negative and sum of all account balances remains strictly conserved (`invariant == 0` drift). | `scripts/concurrency_benchmark.py` |
| **NFR-02** | **Monetary Precision** | Zero floating-point arithmetic (`float`) anywhere in money paths; `NUMERIC(18, 2)` in PostgreSQL and `Decimal` in Python / `BigDecimal` in Kotlin. | Unit tests & code review |
| **NFR-03** | **Security & Compliance** | Constant-time password hashing (`argon2`/`bcrypt`), RBAC `403` enforcement, encrypted PII at rest, append-only ledger/audit tables, zero secrets in Git. | `test_security.py` & `test_rbac.py` |
| **NFR-04** | **Reproducibility** | Fresh `git clone` + `docker compose up --build` starts DB, seeded accounts, API, and Web Portal in one command; Android app connects cleanly via configurable `BASE_URL` (`10.0.2.2:8000` on emulator). | Fresh-clone UAT |
| **NFR-05** | **CI/CD Quality Gates** | Passing GitHub Actions pipelines across all 3 repos (`ruff` + `pytest`, `npm run build`, Gradle `./gradlew test`, `shellcheck` + backup/restore smoke test). | GitHub Actions badges |

## 3. Phase 2: System Architecture & Engineering Design

### 3.1 Multi-Channel Banking Architecture

```mermaid
flowchart LR
    AND["Android Mobile Banking App (Kotlin, Jetpack Compose, Retrofit)"] -->|"HTTPS REST + JWT + Idempotency-Key"| PROXY["Reverse Proxy (Traefik / Nginx)"]
    WEB["Web Banking Portal (React, TypeScript)"] -->|"HTTPS REST + JWT + Idempotency-Key"| PROXY
    PROXY --> API["Core Banking Ledger API (FastAPI, Decimal, RBAC)"]
    API -->|"ACID Tx + FOR UPDATE + Append-Only Audit"| DB[("PostgreSQL 16 (Double-Entry Ledger)")]
    API -->|"GET /metrics"| PROM["Prometheus + Grafana (Repo 3)"]
    DB -->|"Encrypted pg_dump + Checksum"| BK["Backup & DR Scripts (CI-Verified)"]
```

### 3.2 ACID Idempotent Transfer Sequence (Mobile/Web → Core Ledger)

```mermaid
sequenceDiagram
    participant App as Android / Web Client
    participant API as Core Ledger API
    participant DB as PostgreSQL 16

    App->>App: Generate UUID Idempotency-Key
    App->>API: POST /api/v1/transfers (Header: Idempotency-Key, JWT)
    API->>DB: BEGIN TRANSACTION
    API->>DB: Check idempotency_keys table
    alt Key Already Processed
        DB-->>API: Return cached transfer receipt
        API-->>App: 200 OK (Original Receipt — Zero Double-Charge)
    else New Transfer
        API->>DB: SELECT * FROM accounts WHERE id IN (from, to) ORDER BY id FOR UPDATE
        API->>API: Validate status==ACTIVE & balance >= amount
        API->>DB: INSERT journal_entries + 2 balanced ledger_lines (DR/CR)
        API->>DB: UPDATE accounts SET balance = ...
        API->>DB: INSERT immutable audit_logs + idempotency_keys
        API->>DB: COMMIT
        API-->>App: 201 Created (Transfer Receipt)
    end
```

### 3.3 Core Relational & Double-Entry Schema (PostgreSQL)

```sql
CREATE TABLE users (
    user_id               UUID PRIMARY KEY,
    email                 TEXT UNIQUE NOT NULL,
    password_hash         TEXT NOT NULL,
    role                  TEXT NOT NULL CHECK (role IN ('customer', 'maker', 'auditor')),
    encrypted_national_id TEXT NOT NULL,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE accounts (
    account_id     UUID PRIMARY KEY,
    account_number TEXT UNIQUE NOT NULL,
    user_id        UUID NOT NULL REFERENCES users(user_id),
    currency       CHAR(3) NOT NULL DEFAULT 'IDR',
    balance        NUMERIC(18, 2) NOT NULL CHECK (balance >= 0),
    status         TEXT NOT NULL CHECK (status IN ('ACTIVE', 'FROZEN')) DEFAULT 'ACTIVE',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE journal_entries (
    entry_id        UUID PRIMARY KEY,
    idempotency_key UUID UNIQUE NOT NULL,
    reference_code  TEXT UNIQUE NOT NULL,
    description     TEXT NOT NULL,
    created_by      UUID NOT NULL REFERENCES users(user_id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ledger_lines (
    line_id     BIGSERIAL PRIMARY KEY,
    entry_id    UUID NOT NULL REFERENCES journal_entries(entry_id),
    account_id  UUID NOT NULL REFERENCES accounts(account_id),
    direction   TEXT NOT NULL CHECK (direction IN ('DEBIT', 'CREDIT')),
    amount      NUMERIC(18, 2) NOT NULL CHECK (amount > 0),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE audit_logs (
    audit_id      BIGSERIAL PRIMARY KEY,
    actor_id      UUID NOT NULL,
    actor_role    TEXT NOT NULL,
    action        TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id   TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_ledger_account_time ON ledger_lines (account_id, created_at DESC);
CREATE INDEX idx_audit_created ON audit_logs (created_at DESC);
```

> **Database-Level Immutability:** Add a PostgreSQL trigger rejecting `UPDATE` and `DELETE` on both `ledger_lines` and `audit_logs` so financial history can only be corrected via reversing journal entries—matching real core banking compliance.

### 3.4 Shared REST API Contract (Consumed by Web & Android)

| Method & Path | Auth / Role | Request / Headers | Response | Error Codes |
| :--- | :--- | :--- | :--- | :--- |
| `POST /api/v1/auth/login` | Public | `{ "email", "password" }` | `{ "access_token", "token_type", "role", "user_id" }` | `401` |
| `GET /api/v1/accounts` | JWT (`customer` own / `maker` & `auditor` all) | None | List of accounts (`account_id`, `account_number`, `balance`, `status`) | `401`, `403` |
| `GET /api/v1/accounts/{id}/statement` | JWT (Owner / `auditor`) | `?limit=20&offset=0` | Paginated `ledger_lines` joined with `journal_entries` | `401`, `403`, `404` |
| `POST /api/v1/transfers` | JWT (`customer`) | Header: `Idempotency-Key: <UUID>` + `{ "from_account_id", "to_account_number", "amount", "description" }` | `201 Created` (new) or `200 OK` (idempotent replay) receipt | `400`, `401`, `403`, `409`, `422` |
| `PATCH /api/v1/accounts/{id}/status` | JWT (`maker`) | `{ "status": "ACTIVE\|FROZEN", "reason" }` | Updated account + audit log entry | `401`, `403`, `404` |
| `GET /api/v1/audit-logs` | JWT (`auditor`) | `?limit=50` | Chronological immutable audit records | `401`, `403` |
| `GET /health` & `GET /metrics` | Public | None | DB connectivity + transfer count / latency metrics | `503` |

### 3.5 Architecture Decision Records (ADRs)

| ADR | Decision | Rationale | Trade-Off & 10x Scale Evolution |
| :--- | :--- | :--- | :--- |
| **ADR-01** | **Double-Entry Ledger + Materialized Balance** | Storing immutable `ledger_lines` gives full financial auditability while maintaining a locked `accounts.balance` column keeps balance reads `O(1)`. | Slightly higher write cost per transfer; add a nightly reconciliation job verifying `SUM(credits - debits) == accounts.balance`. |
| **ADR-02** | **Deterministic Row Locking (`ORDER BY account_id FOR UPDATE`)** | Locking accounts in ascending UUID order prevents deadlocks when Alice sends to Bob at the exact same millisecond Bob sends to Alice. | Serializes hot merchant accounts under extreme contention; at 10x scale, shard hot settlement accounts or use asynchronous sub-ledger batching. |
| **ADR-03** | **FastAPI (Python) + OpenAPI over Spring Boot for 4-Day Sprint** | Auto-generated OpenAPI spec speeds up parallel integration with both React/TypeScript and Kotlin Retrofit within 4 days while preserving strict `Decimal` precision and async tests. | Enterprise banks often standardize on Java/Spring Boot or Go; clean layered service/repository boundaries keep the architecture directly portable. |
| **ADR-04** | **Client-Generated `Idempotency-Key` for Mobile & Web** | Mobile banking operates over unstable cellular networks; client-generated UUIDs allow safe automatic retries without risking double debits. | Requires indexing `idempotency_key` and setting a retention TTL (e.g., 24–72h in Redis/PostgreSQL) at high scale. |

## 4. Phase 3: Test Strategy (Unit, Concurrency, SIT & UAT)

### 4.1 Automated Backend & Security Tests (`pytest`)

| Test Case ID | Scenario Covered | Expected Result | Maps To |
| :--- | :--- | :--- | :--- |
| **TC-01** | Standard P2P transfer (`100.00`) | Source debited `100.00`, dest credited `100.00`, 2 balanced `ledger_lines` written, audit log recorded | FR-02, FR-03 |
| **TC-02** | Duplicate `Idempotency-Key` retry | Second call returns `200 OK` with original `entry_id`; account only debited once | FR-04 |
| **TC-03** | Insufficient balance (`balance < amount`) | Returns `409 Conflict`; zero ledger rows inserted; balances unchanged | FR-03 |
| **TC-04** | Transfer on `FROZEN` account | Returns `409 Conflict`; audit event logged | FR-07 |
| **TC-05** | RBAC boundary checks | `customer` calling `GET /audit-logs` or `PATCH /status` returns `403`; `customer` reading another user's statement returns `403` | FR-01, NFR-03 |
| **TC-06** | PII encryption & DB immutability | Raw DB query shows `encrypted_national_id` is ciphertext; `DELETE FROM ledger_lines` or `UPDATE audit_logs` raises PostgreSQL error | FR-06, NFR-03 |
| **TC-07** | **100-Thread Concurrent Double-Spend Attack** | Account starts with `1000.00`; 100 concurrent `100.00` transfers fire simultaneously → **exactly 10 succeed, 90 fail (`409`), final balance == `0.00`, total system money conserved** | NFR-01, FR-03 |

### 4.2 Concurrency & Performance Benchmark (`scripts/concurrency_benchmark.py`)

Run locally and record **real measured numbers** (never fabricate):

| Metric | Protocol | Measured Result (Fill After Run) |
| :--- | :--- | :--- |
| Concurrent Transfer Workers | 100 concurrent requests | `[TBD — run concurrency_benchmark.py]` |
| Double-Spend / Negative Balance Count | Must equal `0` | `[TBD — run concurrency_benchmark.py]` |
| Ledger Conservation Drift (`SUM(DR) - SUM(CR)`) | Must equal `0.00` | `[TBD — run concurrency_benchmark.py]` |
| Throughput & p95/p99 Latency | Transfers/sec & ms | `[TBD — run concurrency_benchmark.py]` |

### 4.3 User Acceptance Testing (UAT) & Cross-Channel Sign-Off

| UAT ID | Acceptance Scenario | Steps | Pass Criteria | Status |
| :--- | :--- | :--- | :--- | :---: |
| **UAT-01** | One-Command Backend & Web Launch | Fresh clone `core-banking-ledger-api`, run `docker compose up --build` | PostgreSQL, seeded demo accounts, FastAPI (`/docs`), and React Web Portal load cleanly | `[ ]` |
| **UAT-02** | Cross-Channel Sync (Android → Web) | Log into Kotlin Android app, execute a P2P transfer, then refresh Web Banking Portal | Updated balances, statement lines, and audit log appear immediately on Web | `[ ]` |
| **UAT-03** | Mobile Retry Safety | Send a transfer with the same `Idempotency-Key` twice (simulating 4G retry) | Original receipt returned; zero double-debit | `[ ]` |
| **UAT-04** | Maker-Checker & Audit Governance | Log into Web as `maker` and freeze account; log in as `auditor` | Frozen account blocks transfers (`409`); `auditor` sees immutable audit trail with redacted PII | `[ ]` |
| **UAT-05** | Encrypted Backup & Restore DR | Run `backup.sh` and `restore.sh` in `banking-ops-dr-stack` (and inspect CI) | Checksum verified; canary ledger rows restored identically | `[ ]` |
| **UAT-06** | CI & NDA Audit | Inspect GitHub Actions across all 3 repos + commit history | All CI badges green, Conventional Commits, zero real client names or secrets | `[ ]` |

## 5. Phase 4: CI/CD, Deployment & Operations Runbook

### 5.1 CI/CD Across All 3 Repositories
- **Repo 1 (`core-banking-ledger-api`):** `ruff check`, `pytest` against `postgres:16-alpine` (including 100-thread double-spend test), `npm ci && npm run build` for React Web Portal.
- **Repo 2 (`mobile-banking-android`):** `./gradlew testDebugUnitTest lint` on GitHub Actions (`ubuntu-latest` + JDK 17).
- **Repo 3 (`banking-ops-dr-stack`):** `docker compose config -q`, `shellcheck scripts/*.sh`, and automated Postgres encrypted backup + restore canary verification.

### 5.2 Operations & Incident Runbook

| Failure Mode | Detection Signal | Immediate Mitigation |
| :--- | :--- | :--- |
| **PostgreSQL Unreachable** | `GET /health` returns `503` | Reject transfers fail-closed (`503`); mobile/web clients retain `Idempotency-Key` for safe retry once DB recovers. |
| **Suspected Ledger Drift** | Reconciliation query `SUM(CR) - SUM(DR) != balance` | Freeze affected accounts via `maker` endpoint, inspect immutable `audit_logs`, and execute point-in-time recovery from `banking-ops-dr-stack`. |
| **Bad Application Release** | CI fails or `/health` fails post-deploy | Roll back to last tagged Docker image/commit (`git checkout <tag> && docker compose up --build -d`). |
