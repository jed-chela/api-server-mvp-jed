-- Migration 001: PLAN-0002 & PLAN-0003 schema updates for PostgreSQL
-- Safe to run idempotently on existing databases.

ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_url VARCHAR;

ALTER TABLE family_members ADD COLUMN IF NOT EXISTS display_name VARCHAR;
ALTER TABLE family_members ADD COLUMN IF NOT EXISTS birthdate DATE;
ALTER TABLE family_members ADD COLUMN IF NOT EXISTS passport VARCHAR;

CREATE TABLE IF NOT EXISTS family_invite_links (
    id SERIAL PRIMARY KEY,
    space_id INTEGER NOT NULL REFERENCES family_spaces(id) ON DELETE CASCADE,
    token VARCHAR NOT NULL UNIQUE,
    role VARCHAR NOT NULL DEFAULT 'member',
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    expires_at TIMESTAMP NOT NULL,
    max_uses INTEGER,
    use_count INTEGER NOT NULL DEFAULT 0,
    revoked_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS notifications (
    id SERIAL PRIMARY KEY,
    space_id INTEGER NOT NULL REFERENCES family_spaces(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR NOT NULL,
    subtitle VARCHAR,
    type VARCHAR NOT NULL,
    reference_id INTEGER,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS reward_tiers (
    id SERIAL PRIMARY KEY,
    name VARCHAR NOT NULL,
    min_points INTEGER NOT NULL,
    badge_icon VARCHAR,
    sort_order INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS badges (
    id SERIAL PRIMARY KEY,
    name VARCHAR NOT NULL,
    description VARCHAR,
    points_cost INTEGER NOT NULL DEFAULT 0,
    tier_id INTEGER REFERENCES reward_tiers(id) ON DELETE SET NULL,
    icon VARCHAR
);

CREATE TABLE IF NOT EXISTS point_transactions (
    id SERIAL PRIMARY KEY,
    space_id INTEGER NOT NULL REFERENCES family_spaces(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    chore_id INTEGER REFERENCES chores(id) ON DELETE SET NULL,
    points INTEGER NOT NULL,
    tx_type VARCHAR NOT NULL,
    description VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS badge_claims (
    id SERIAL PRIMARY KEY,
    space_id INTEGER NOT NULL REFERENCES family_spaces(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    badge_id INTEGER NOT NULL REFERENCES badges(id) ON DELETE CASCADE,
    points_spent INTEGER NOT NULL DEFAULT 0,
    claimed_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS chat_channels (
    id SERIAL PRIMARY KEY,
    space_id INTEGER NOT NULL REFERENCES family_spaces(id) ON DELETE CASCADE,
    name VARCHAR NOT NULL,
    is_direct BOOLEAN NOT NULL DEFAULT FALSE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS channel_members (
    id SERIAL PRIMARY KEY,
    channel_id INTEGER NOT NULL REFERENCES chat_channels(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    last_read_message_id INTEGER,
    joined_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id SERIAL PRIMARY KEY,
    channel_id INTEGER NOT NULL REFERENCES chat_channels(id) ON DELETE CASCADE,
    sender_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    content VARCHAR NOT NULL,
    media_url VARCHAR,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS support_tickets (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    space_id INTEGER REFERENCES family_spaces(id) ON DELETE SET NULL,
    status VARCHAR NOT NULL DEFAULT 'open',
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS support_messages (
    id SERIAL PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES support_tickets(id) ON DELETE CASCADE,
    sender_type VARCHAR NOT NULL,
    sender_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    content VARCHAR NOT NULL,
    media_url VARCHAR,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
