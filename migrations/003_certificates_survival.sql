-- Keyvora Migration 003: Verified Certificates & Survival Mode Scores

CREATE TABLE IF NOT EXISTS certificates (
    id SERIAL PRIMARY KEY,
    verification_id VARCHAR(48) UNIQUE NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    result_id INTEGER UNIQUE NOT NULL REFERENCES results(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS ix_certificates_verification_id ON certificates (verification_id);
CREATE INDEX IF NOT EXISTS ix_certificates_user_id ON certificates (user_id);

CREATE TABLE IF NOT EXISTS survival_scores (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    level VARCHAR(20) NOT NULL,
    score INTEGER NOT NULL,
    wave INTEGER NOT NULL,
    wpm DOUBLE PRECISION NOT NULL,
    accuracy DOUBLE PRECISION NOT NULL,
    words_destroyed INTEGER NOT NULL DEFAULT 0,
    longest_combo INTEGER NOT NULL DEFAULT 0,
    duration_seconds INTEGER NOT NULL DEFAULT 0,
    client_score_id VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_survival_scores_user_id ON survival_scores (user_id);
CREATE INDEX IF NOT EXISTS ix_survival_scores_level ON survival_scores (level);
CREATE INDEX IF NOT EXISTS ix_survival_scores_client_score_id ON survival_scores (client_score_id);
