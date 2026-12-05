ALTER TABLE institutions ADD COLUMN personal INTEGER NOT NULL DEFAULT 0;
UPDATE institutions SET personal=1 WHERE name='Personal workspace' AND id IN (SELECT institution_id FROM memberships GROUP BY institution_id HAVING count(*)=1 AND min(role)='student');
