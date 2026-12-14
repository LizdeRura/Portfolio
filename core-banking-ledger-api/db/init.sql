-- Core Banking Double-Entry Ledger Schema (PostgreSQL 16)
-- Currency default: IDR | Exact fixed-point NUMERIC(18, 2)

CREATE TABLE IF NOT EXISTS users (
    user_id               UUID PRIMARY KEY,
    email                 TEXT UNIQUE NOT NULL,
    password_hash         TEXT NOT NULL,
    role                  TEXT NOT NULL CHECK (role IN ('customer', 'maker', 'auditor')),
    encrypted_national_id TEXT NOT NULL,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS accounts (
    account_id     UUID PRIMARY KEY,
    account_number TEXT UNIQUE NOT NULL,
    user_id        UUID NOT NULL REFERENCES users(user_id),
    currency       CHAR(3) NOT NULL DEFAULT 'IDR',
    balance        NUMERIC(18, 2) NOT NULL CHECK (balance >= 0),
    status         TEXT NOT NULL CHECK (status IN ('ACTIVE', 'FROZEN')) DEFAULT 'ACTIVE',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS journal_entries (
    entry_id        UUID PRIMARY KEY,
    idempotency_key UUID UNIQUE NOT NULL,
    reference_code  TEXT UNIQUE NOT NULL,
    description     TEXT NOT NULL,
    created_by      UUID NOT NULL REFERENCES users(user_id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ledger_lines (
    line_id     BIGSERIAL PRIMARY KEY,
    entry_id    UUID NOT NULL REFERENCES journal_entries(entry_id),
    account_id  UUID NOT NULL REFERENCES accounts(account_id),
    direction   TEXT NOT NULL CHECK (direction IN ('DEBIT', 'CREDIT')),
    amount      NUMERIC(18, 2) NOT NULL CHECK (amount > 0),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    audit_id      BIGSERIAL PRIMARY KEY,
    actor_id      UUID NOT NULL,
    actor_role    TEXT NOT NULL,
    action        TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id   TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Composite indexes for paginated statements and chronological compliance audits
CREATE INDEX IF NOT EXISTS idx_ledger_account_time
    ON ledger_lines (account_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_created
    ON audit_logs (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_accounts_user_id
    ON accounts (user_id);

-- Database-level immutability: block UPDATE and DELETE on ledger_lines & audit_logs
CREATE OR REPLACE FUNCTION prevent_financial_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Immutability violation: % on % is prohibited; post a reversing entry instead',
        TG_OP, TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_ledger_lines_immutable ON ledger_lines;
CREATE TRIGGER trg_ledger_lines_immutable
    BEFORE UPDATE OR DELETE ON ledger_lines
    FOR EACH ROW EXECUTE FUNCTION prevent_financial_mutation();

DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;
CREATE TRIGGER trg_audit_logs_immutable
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION prevent_financial_mutation();
