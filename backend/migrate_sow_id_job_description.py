"""Idempotent migration for customer SOW/Requirement ID and Job Description columns."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "talentflow.db"


def main() -> None:
    if not DB_PATH.exists():
        raise SystemExit(f"Database not found: {DB_PATH}. Start the TalentFlow backend once first.")
    with sqlite3.connect(DB_PATH) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(requirements)")}
        migrations = {
            "req_id": "TEXT DEFAULT ''",
            "description": "TEXT DEFAULT ''",
        }
        for column, ddl in migrations.items():
            if column not in columns:
                conn.execute(f"ALTER TABLE requirements ADD COLUMN {column} {ddl}")
                print(f"Added requirements.{column}")
            else:
                print(f"requirements.{column} already exists")
        conn.commit()
    print("Migration completed. Existing requirement records were preserved.")


if __name__ == "__main__":
    main()
