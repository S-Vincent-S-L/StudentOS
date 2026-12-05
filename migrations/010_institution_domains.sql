CREATE TABLE institution_domains(
  domain TEXT PRIMARY KEY,
  institution TEXT NOT NULL UNIQUE REFERENCES institutions(id) ON DELETE CASCADE
);
