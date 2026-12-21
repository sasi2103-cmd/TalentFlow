"""Idempotent SQLite migration for SOW / Requirement ID and Job Description."""
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "talentflow.db"

def main():
    if not DB.exists():
        raise SystemExit(f"Database not found: {DB}. Start the backend once to initialize it.")
    with sqlite3.connect(DB) as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(requirements)")}
        if "req_id" not in cols:
            conn.execute("ALTER TABLE requirements ADD COLUMN req_id TEXT DEFAULT ''")
            print("Added requirements.req_id")
        else:
            print("requirements.req_id already exists")
        if "description" not in cols:
            conn.execute("ALTER TABLE requirements ADD COLUMN description TEXT DEFAULT ''")
            print("Added requirements.description")
        else:
            print("requirements.description already exists")
        conn.commit()
    print("Migration completed. Existing requirement records were preserved.")

if __name__ == "__main__":
    main()
