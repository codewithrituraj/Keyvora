-- Keyvora PostgreSQL Schema for Supabase
-- Matches SQLAlchemy models in app/models.py

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(40) UNIQUE,
    password_hash VARCHAR(255),
    google_sub VARCHAR(128) UNIQUE,
    email VARCHAR(255),
    display_name VARCHAR(80) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_users_username ON users (username);
CREATE INDEX IF NOT EXISTS ix_users_google_sub ON users (google_sub);

CREATE TABLE IF NOT EXISTS results (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    level VARCHAR(20) NOT NULL,
    mode VARCHAR(20) NOT NULL DEFAULT 'standard',
    language VARCHAR(24),
    duration INTEGER NOT NULL,
    wpm DOUBLE PRECISION NOT NULL,
    raw_wpm DOUBLE PRECISION NOT NULL,
    accuracy DOUBLE PRECISION NOT NULL,
    consistency DOUBLE PRECISION NOT NULL,
    symbol_accuracy DOUBLE PRECISION,
    correct_chars INTEGER NOT NULL DEFAULT 0,
    incorrect_chars INTEGER NOT NULL DEFAULT 0,
    extra_chars INTEGER NOT NULL DEFAULT 0,
    missed_chars INTEGER NOT NULL DEFAULT 0,
    client_test_id VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_results_user_id ON results (user_id);
CREATE INDEX IF NOT EXISTS ix_results_level ON results (level);
CREATE INDEX IF NOT EXISTS ix_results_mode ON results (mode);
CREATE INDEX IF NOT EXISTS ix_results_duration ON results (duration);
CREATE INDEX IF NOT EXISTS ix_results_client_test_id ON results (client_test_id);
CREATE INDEX IF NOT EXISTS ix_results_created_at ON results (created_at);

CREATE TABLE IF NOT EXISTS key_stats (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key VARCHAR(16) NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    mistakes INTEGER NOT NULL DEFAULT 0,
    avg_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    CONSTRAINT uq_user_key UNIQUE (user_id, key)
);

CREATE INDEX IF NOT EXISTS ix_key_stats_user_id ON key_stats (user_id);

CREATE TABLE IF NOT EXISTS xp_profile (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    xp INTEGER NOT NULL DEFAULT 0,
    level INTEGER NOT NULL DEFAULT 1,
    streak INTEGER NOT NULL DEFAULT 0,
    last_active_date VARCHAR(10)
);

CREATE TABLE IF NOT EXISTS badges (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    badge_id VARCHAR(40) NOT NULL,
    unlocked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_user_badge UNIQUE (user_id, badge_id)
);

CREATE INDEX IF NOT EXISTS ix_badges_user_id ON badges (user_id);
