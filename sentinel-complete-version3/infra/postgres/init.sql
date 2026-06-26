-- =============================================================
--  SENTINEL-FRAUD-SOC v2 — Initialisation PostgreSQL
-- =============================================================

-- Extension UUID
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ─────────────────────────────────────────
--  AUTH & KYC
-- ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS users (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    username        VARCHAR(100) UNIQUE NOT NULL,
    email           VARCHAR(255) UNIQUE NOT NULL,
    password_hash   TEXT NOT NULL,
    role            VARCHAR(20) DEFAULT 'analyst'
                    CHECK (role IN ('admin','analyst','viewer')),
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kyc_verifications (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id         UUID REFERENCES users(id) ON DELETE CASCADE,
    status          VARCHAR(20) DEFAULT 'pending'
                    CHECK (status IN ('pending','approved','rejected','expired')),
    provider        VARCHAR(50),
    provider_ref    VARCHAR(255),
    confidence_score FLOAT CHECK (confidence_score BETWEEN 0 AND 1),
    document_type   VARCHAR(50),
    verified_at     TIMESTAMPTZ,
    expires_at      TIMESTAMPTZ,
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ─────────────────────────────────────────
--  TRANSACTIONS
-- ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS transactions (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    external_id     VARCHAR(255) UNIQUE,
    account_from    VARCHAR(100) NOT NULL,
    account_to      VARCHAR(100) NOT NULL,
    amount          DECIMAL(15,2) NOT NULL CHECK (amount > 0),
    currency        CHAR(3) DEFAULT 'EUR',
    transaction_type VARCHAR(50),
    ip_address      INET,
    country         CHAR(2),
    device_id       VARCHAR(255),
    channel         VARCHAR(20) CHECK (channel IN ('web','mobile','api','atm')),
    -- Scoring
    fraud_score     FLOAT CHECK (fraud_score BETWEEN 0 AND 1),
    risk_level      VARCHAR(10) CHECK (risk_level IN ('low','medium','high','critical')),
    status          VARCHAR(20) DEFAULT 'pending'
                    CHECK (status IN ('pending','validated','blocked','reviewing')),
    -- Biométrie
    biometric_score FLOAT CHECK (biometric_score BETWEEN 0 AND 1),
    is_bot          BOOLEAN DEFAULT FALSE,
    -- Méta
    metadata        JSONB DEFAULT '{}',
    processed_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_transactions_account_from  ON transactions(account_from);
CREATE INDEX IF NOT EXISTS idx_transactions_account_to    ON transactions(account_to);
CREATE INDEX IF NOT EXISTS idx_transactions_created_at    ON transactions(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_transactions_fraud_score   ON transactions(fraud_score DESC);
CREATE INDEX IF NOT EXISTS idx_transactions_status        ON transactions(status);

-- ─────────────────────────────────────────
--  XAI — Explications SHAP
-- ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS xai_explanations (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    transaction_id  UUID REFERENCES transactions(id) ON DELETE CASCADE,
    model_version   VARCHAR(50),
    fraud_score     FLOAT,
    shap_values     JSONB NOT NULL,   -- {feature: shap_value, ...}
    top_features    JSONB NOT NULL,   -- [{name, value, contribution}, ...]
    explanation_text TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ─────────────────────────────────────────
--  ALERTES
-- ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS alerts (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    transaction_id  UUID REFERENCES transactions(id) ON DELETE SET NULL,
    level           VARCHAR(10) CHECK (level IN ('low','medium','high','critical')),
    type            VARCHAR(50),
    title           VARCHAR(255),
    description     TEXT,
    channels_sent   TEXT[] DEFAULT '{}',
    is_acknowledged BOOLEAN DEFAULT FALSE,
    acknowledged_by UUID REFERENCES users(id),
    acknowledged_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alerts_level       ON alerts(level);
CREATE INDEX IF NOT EXISTS idx_alerts_created_at  ON alerts(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_acknowledged ON alerts(is_acknowledged);

-- ─────────────────────────────────────────
--  AUDIT TRAIL
-- ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS audit_logs (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id     UUID REFERENCES users(id) ON DELETE SET NULL,
    action      VARCHAR(100) NOT NULL,
    resource    VARCHAR(100),
    resource_id UUID,
    ip_address  INET,
    details     JSONB DEFAULT '{}',
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_user_id    ON audit_logs(user_id);

-- ─────────────────────────────────────────
--  SEED : utilisateur admin par défaut
-- ─────────────────────────────────────────

INSERT INTO users (username, email, password_hash, role)
VALUES (
    'admin',
    'admin@sentinel.io',
    crypt('Admin@Sentinel2026!', gen_salt('bf', 10)),
    'admin'
) ON CONFLICT (username) DO NOTHING;
