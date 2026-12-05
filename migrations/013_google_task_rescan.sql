-- Reclassify existing inbox messages with the current task rules.
-- This changes only the Gmail pagination cursor; messages and saved tasks remain untouched.
UPDATE accounts SET cursor='{}', next_run=0 WHERE provider='google';
