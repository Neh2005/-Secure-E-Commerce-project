# diag_db.py — run from project root
# Debug script that checks the SQLite database file path, permissions, and
# raw sqlite3 connectivity to diagnose environment or filesystem issues.

import os, sqlite3, stat
from pathlib import Path
from config import Config

print("Working directory:", os.getcwd())
db_url = Config.SQLALCHEMY_DATABASE_URI
print("Config.SQLALCHEMY_DATABASE_URI =", db_url)

if isinstance(db_url, str) and db_url.startswith('sqlite:///'):
    db_path_str = db_url.replace('sqlite:///', '', 1)
    p = Path(db_path_str).resolve()
    print("Resolved DB path:", p)
    print("Parent folder:", p.parent)
    print("Parent exists:", p.parent.exists())
    try:
        mode = p.parent.stat().st_mode
        print("Parent perms (stat):", oct(mode))
    except Exception as e:
        print("Could not stat parent:", e)
    print("DB file exists:", p.exists())
    if p.exists():
        try:
            print("DB file size (bytes):", p.stat().st_size)
        except Exception as e:
            print("Could not stat file:", e)

    # check write permission
    can_write_parent = os.access(str(p.parent), os.W_OK)
    print("Process can write to parent folder:", can_write_parent)

    # try opening sqlite connection directly
    try:
        print("Attempting to open (sqlite3.connect)...")
        conn = sqlite3.connect(str(p))
        conn.execute("PRAGMA journal_mode;")
        conn.close()
        print("sqlite3.connect succeeded.")
    except Exception as e:
        print("sqlite3.connect failed:", type(e), e)
else:
    print("DB URL is not a sqlite file URL; manual check required:", db_url)
