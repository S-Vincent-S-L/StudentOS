"""Local backup and verification commands. Destinations must be new files."""
import argparse
import os
import sqlite3
from pathlib import Path
from .db import ROOT,connection

def backup(destination):
    if os.getenv("DATABASE_URL"):
        raise SystemExit("Use pg_dump for PostgreSQL. See docs/DEPLOYMENT.md.")
    if not Path(os.getenv("STUDENTOS_DB",str(ROOT/"var/studentos.db"))).is_file():
        raise SystemExit("Source database is missing.")
    with destination.open("xb"):
        pass
    with connection() as source,sqlite3.connect(destination) as target:
        source.backup(target)
        if target.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
            raise RuntimeError("Backup verification failed.")
    destination.chmod(0o600)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    backup(args.destination)
    print("Backup verified.")
