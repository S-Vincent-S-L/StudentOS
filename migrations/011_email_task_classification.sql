ALTER TABLE classifications ADD COLUMN message_type TEXT NOT NULL DEFAULT 'information';
ALTER TABLE classifications ADD COLUMN task_title TEXT NOT NULL DEFAULT '';
ALTER TABLE classifications ADD COLUMN task_summary TEXT NOT NULL DEFAULT '';
ALTER TABLE classifications ADD COLUMN task_confidence TEXT NOT NULL DEFAULT 'low';
-- Re-scan connected inboxes once so existing mail gets the richer local classification.
UPDATE accounts SET cursor='{}', next_run=0 WHERE provider IN ('google','microsoft','teams');
