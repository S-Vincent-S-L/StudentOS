CREATE TABLE attachments(id TEXT PRIMARY KEY, publication TEXT NOT NULL REFERENCES publications(id) ON DELETE CASCADE, owner TEXT NOT NULL REFERENCES users(id), filename TEXT NOT NULL, content BLOB NOT NULL, created BIGINT NOT NULL);
CREATE INDEX attachments_publication ON attachments(publication);
CREATE TABLE ai_usage(owner TEXT NOT NULL REFERENCES users(id), day TEXT NOT NULL, count INTEGER NOT NULL, PRIMARY KEY(owner,day));
