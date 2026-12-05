ALTER TABLE publications ADD COLUMN registration_deadline TEXT NOT NULL DEFAULT '';
ALTER TABLE publications ADD COLUMN review TEXT NOT NULL DEFAULT 'published';
ALTER TABLE calendar ADD COLUMN publication_id TEXT REFERENCES publications(id) ON DELETE SET NULL;
CREATE UNIQUE INDEX calendar_publication ON calendar(owner,publication_id);
CREATE INDEX publication_audience ON publications(institution,audience,department,course);
