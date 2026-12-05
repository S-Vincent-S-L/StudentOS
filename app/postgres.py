"""Portable bindings for the small SQL subset used by the repositories."""
import re

class Row(dict):
    def __getitem__(self,key):
        if isinstance(key,int):
            return tuple(self.values())[key]
        return super().__getitem__(key)

def row_factory(cursor):
    columns=[c.name for c in cursor.description] if cursor.description else []
    return lambda values:Row(zip(columns,values))

class Postgres:
    def __init__(self,url):
        import psycopg
        # Supabase's transaction pooler does not support prepared statements.
        # Disable Psycopg's automatic preparation so pooled sessions remain safe.
        self.db=psycopg.connect(url,row_factory=row_factory,prepare_threshold=None)
    def execute(self,sql,params=()):
        if sql=="BEGIN IMMEDIATE":
            # Serialize multi-step claims and read/check/write transitions.
            return self.db.execute("SELECT pg_advisory_xact_lock(785104283)")
        sql=sql.replace(" BLOB ", " BYTEA ").replace("instr(lower(title),lower(?))","strpos(lower(title),lower(?))")
        if isinstance(params,dict):
            sql=re.sub(r":([a-zA-Z_]\w*)",r"%(\1)s",sql)
        else:
            sql=sql.replace("?","%s")
            params=tuple(int(v) if isinstance(v,bool) else v for v in params)
        return self.db.execute(sql,params)
