-- Revisit the connected Gmail inbox after task-rule changes so stored suggestions match the current classifier.
UPDATE accounts SET cursor='{}', next_run=0 WHERE provider='google';
