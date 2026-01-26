-- Heist Database Schema
-- Run with: sqlite3 heist.db < schema.sql

-- EVENT LOG (source of truth)
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    event_type TEXT NOT NULL,
    aggregate_type TEXT NOT NULL,  -- 'user' or 'group'
    aggregate_id TEXT NOT NULL,    -- user_id or group_id
    payload TEXT NOT NULL,         -- JSON with full event data
    actor_id TEXT,                 -- user who triggered the event (null for system events)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_events_aggregate ON events(aggregate_type, aggregate_id);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);

-- MATERIALIZED TABLES (derived from events, for fast reads)

-- Users (auto-created from exe.dev headers)
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,  -- UUID
    username TEXT UNIQUE,  -- user-chosen, for discovery (nullable until set)
    email TEXT UNIQUE,  -- from exe.dev header
    display_name TEXT,
    telegram TEXT,  -- for future notifications
    is_admin BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Groups
CREATE TABLE IF NOT EXISTS groups (
    id TEXT PRIMARY KEY,  -- UUID
    name TEXT NOT NULL,
    default_currency TEXT NOT NULL DEFAULT 'EUR',
    invite_token TEXT UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Group membership
CREATE TABLE IF NOT EXISTS group_members (
    group_id TEXT REFERENCES groups(id),
    user_id TEXT REFERENCES users(id),
    is_manager BOOLEAN NOT NULL DEFAULT FALSE,
    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (group_id, user_id)
);

-- Group invites (when inviting by username/email)
CREATE TABLE IF NOT EXISTS group_invites (
    id TEXT PRIMARY KEY,  -- UUID
    group_id TEXT REFERENCES groups(id),
    invited_user_id TEXT REFERENCES users(id),
    invited_by TEXT REFERENCES users(id),
    status TEXT NOT NULL DEFAULT 'pending',  -- 'pending', 'accepted', 'declined'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    responded_at TIMESTAMP
);

-- Expenses
CREATE TABLE IF NOT EXISTS expenses (
    id TEXT PRIMARY KEY,  -- UUID
    group_id TEXT REFERENCES groups(id),
    total_amount_cents INTEGER NOT NULL,  -- sum of all payer contributions
    currency TEXT NOT NULL DEFAULT 'EUR',
    description TEXT,
    expense_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,  -- UTC
    split_type TEXT NOT NULL, -- 'equal', 'percentage', 'shares', 'exact'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by TEXT REFERENCES users(id),
    updated_at TIMESTAMP,
    updated_by TEXT REFERENCES users(id)
);

-- Expense payers (who paid and how much)
CREATE TABLE IF NOT EXISTS expense_payers (
    expense_id TEXT REFERENCES expenses(id) ON DELETE CASCADE,
    user_id TEXT REFERENCES users(id),
    amount_cents INTEGER NOT NULL,  -- how much this person paid
    PRIMARY KEY (expense_id, user_id)
);

-- Expense participants and their share
CREATE TABLE IF NOT EXISTS expense_splits (
    expense_id TEXT REFERENCES expenses(id) ON DELETE CASCADE,
    user_id TEXT REFERENCES users(id),
    share_value INTEGER NOT NULL, -- meaning depends on split_type
    owed_amount_cents INTEGER NOT NULL, -- calculated amount owed in cents
    PRIMARY KEY (expense_id, user_id)
);

-- Settlements (one user pays another)
CREATE TABLE IF NOT EXISTS settlements (
    id TEXT PRIMARY KEY,  -- UUID
    group_id TEXT REFERENCES groups(id),
    paid_by TEXT REFERENCES users(id),
    paid_to TEXT REFERENCES users(id),
    amount_cents INTEGER NOT NULL,  -- stored as cents
    currency TEXT NOT NULL DEFAULT 'EUR',
    note TEXT,
    settlement_date TIMESTAMP NOT NULL,  -- UTC
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by TEXT REFERENCES users(id)
);

-- Activity feed: query events table filtered by aggregate_id (group_id)
-- No separate activity_log table needed

-- Exchange rate cache
CREATE TABLE IF NOT EXISTS exchange_rates (
    currency TEXT PRIMARY KEY,
    rate_to_eur REAL NOT NULL,
    fetched_at TIMESTAMP NOT NULL
);
