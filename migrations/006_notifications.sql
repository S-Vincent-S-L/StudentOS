ALTER TABLE preferences ADD COLUMN email_enabled INTEGER NOT NULL DEFAULT 0;
CREATE TABLE mail_jobs(notification TEXT PRIMARY KEY REFERENCES notifications(id) ON DELETE CASCADE, attempts INTEGER NOT NULL DEFAULT 0, next_run BIGINT NOT NULL DEFAULT 0, lease_until BIGINT NOT NULL DEFAULT 0, lease TEXT NOT NULL DEFAULT '', delivered BIGINT);
CREATE INDEX tasks_reminder ON tasks(reminder,status);
CREATE INDEX calendar_reminder ON calendar(reminder);
CREATE INDEX accounts_queue ON accounts(next_run,lease_until);
