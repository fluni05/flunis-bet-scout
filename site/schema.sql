-- Bet Scout website accounts (Cloudflare D1). Safe to run again: everything is IF NOT EXISTS.
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL DEFAULT '',
  pass_hash TEXT NOT NULL,
  salt TEXT NOT NULL,
  verified INTEGER NOT NULL DEFAULT 0,
  admin INTEGER NOT NULL DEFAULT 0,
  settings TEXT NOT NULL DEFAULT '{}',
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
-- one-use links sent by email: kind = 'verify' or 'reset'
CREATE TABLE IF NOT EXISTS tokens (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  kind TEXT NOT NULL,
  expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS invites (
  code TEXT PRIMARY KEY,
  created_by INTEGER NOT NULL,
  used_by INTEGER,
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bets (
  user_id INTEGER NOT NULL,
  id TEXT NOT NULL,
  paper INTEGER NOT NULL DEFAULT 0,
  data TEXT NOT NULL,
  result TEXT,
  kickoff TEXT,
  updated TEXT NOT NULL,
  PRIMARY KEY (user_id, id, paper)
);
CREATE INDEX IF NOT EXISTS bets_open ON bets(result);
-- login attempt counters (brute-force protection)
CREATE TABLE IF NOT EXISTS attempts (
  k TEXT PRIMARY KEY,
  n INTEGER NOT NULL,
  since INTEGER NOT NULL
);
-- shared data: 'config' (pick settings), 'state' (picks/fixtures for the website), 'tables'
CREATE TABLE IF NOT EXISTS kv (
  k TEXT PRIMARY KEY,
  v TEXT NOT NULL
);
-- test mode only: emails are stored here instead of being sent
CREATE TABLE IF NOT EXISTS outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  to_addr TEXT, subject TEXT, body TEXT, at TEXT
);
