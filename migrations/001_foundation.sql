CREATE TABLE institutions(id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE users(id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, password TEXT NOT NULL, name TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0, timezone TEXT NOT NULL DEFAULT 'UTC', theme TEXT NOT NULL DEFAULT 'auto');
CREATE TABLE memberships(user_id TEXT PRIMARY KEY REFERENCES users(id), institution_id TEXT NOT NULL REFERENCES institutions(id), role TEXT NOT NULL CHECK(role IN ('student','faculty','club','admin')), department TEXT NOT NULL DEFAULT '', club TEXT NOT NULL DEFAULT '');
CREATE TABLE invitations(digest TEXT PRIMARY KEY, institution_id TEXT NOT NULL REFERENCES institutions(id), email TEXT NOT NULL, role TEXT NOT NULL, department TEXT NOT NULL, club TEXT NOT NULL, expires BIGINT NOT NULL);
CREATE TABLE sessions(digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires BIGINT NOT NULL);
CREATE TABLE challenges(digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), purpose TEXT NOT NULL, expires BIGINT NOT NULL);
CREATE TABLE attempts(bucket TEXT PRIMARY KEY, started BIGINT NOT NULL, count INTEGER NOT NULL);
CREATE TABLE audit(id TEXT PRIMARY KEY, actor TEXT REFERENCES users(id), action TEXT NOT NULL, object_id TEXT NOT NULL, at BIGINT NOT NULL);
