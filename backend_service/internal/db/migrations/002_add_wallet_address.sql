-- 002_add_wallet_address.sql
ALTER TABLE users ADD COLUMN IF NOT EXISTS wallet_address TEXT NOT NULL DEFAULT '';

CREATE INDEX IF NOT EXISTS users_wallet_address_idx ON users (wallet_address);
