-- Keyvora Migration 004: 1v1 Typing Battles

CREATE TABLE IF NOT EXISTS battles (
    id SERIAL PRIMARY KEY,
    room_code VARCHAR(12) NOT NULL,
    mode VARCHAR(20) NOT NULL,
    level VARCHAR(20) NOT NULL,
    language VARCHAR(24),
    duration_or_null INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    winner_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    status VARCHAR(20) NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_battles_room_code ON battles (room_code);
CREATE INDEX IF NOT EXISTS ix_battles_finished_at ON battles (finished_at);
CREATE INDEX IF NOT EXISTS ix_battles_winner_user_id ON battles (winner_user_id);

CREATE TABLE IF NOT EXISTS battle_players (
    id SERIAL PRIMARY KEY,
    battle_id INTEGER NOT NULL REFERENCES battles(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    display_name VARCHAR(80) NOT NULL,
    wpm DOUBLE PRECISION NOT NULL DEFAULT 0,
    accuracy DOUBLE PRECISION NOT NULL DEFAULT 100,
    progress DOUBLE PRECISION NOT NULL DEFAULT 0,
    finished BOOLEAN NOT NULL DEFAULT FALSE,
    result VARCHAR(16) NOT NULL,
    xp_gained INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS ix_battle_players_battle_id ON battle_players (battle_id);
CREATE INDEX IF NOT EXISTS ix_battle_players_user_id ON battle_players (user_id);
