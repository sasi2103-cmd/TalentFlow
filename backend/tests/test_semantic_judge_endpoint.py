import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.requests import Request

from app import main


class SemanticJudgeEndpointTests(unittest.TestCase):
    def test_judgment_is_saved_and_blended_with_rule_score(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as temp_dir:
            database = Path(temp_dir) / "test.db"
            conn = sqlite3.connect(database)
            conn.executescript("""
                CREATE TABLE requirements (
                    id INTEGER PRIMARY KEY, title TEXT, description TEXT, responsibilities TEXT,
                    deliverables TEXT, acceptance_criteria TEXT, project_domain TEXT,
                    experience_years INTEGER, max_experience_years INTEGER, location TEXT,
                    skills TEXT, desirable_skills TEXT
                );
                CREATE TABLE resumes (
                    id INTEGER PRIMARY KEY, name TEXT, filename TEXT, email TEXT, phone TEXT,
                    experience_years INTEGER, primary_skill TEXT, secondary_skills TEXT, text TEXT
                );
                CREATE TABLE matches (
                    id INTEGER PRIMARY KEY, requirement_id INTEGER, resume_id INTEGER, score REAL,
                    match_details TEXT, updated_at TEXT
                );
                CREATE TABLE audit_log (
                    id INTEGER PRIMARY KEY, user_id INTEGER, user_name TEXT, role TEXT,
                    action TEXT, detail TEXT
                );
            """)
            conn.execute("INSERT INTO requirements VALUES (1,'Python API Developer','Build APIs','','','','',3,0,'','Python, FastAPI','')")
            conn.execute("INSERT INTO resumes VALUES (1,'Sample Candidate','sample.pdf','sample@example.com','',4,'Backend Developer','Python, FastAPI','Built APIs with Python and FastAPI.')")
            conn.execute("INSERT INTO matches VALUES (1,1,1,60,'{}','')")
            conn.commit()
            conn.close()

            scope = {
                "type": "http", "method": "POST", "path": "/api/matches/1/semantic-judge",
                "headers": [], "query_string": b"", "scheme": "http",
                "server": ("test", 80), "client": ("test", 1),
                "state": {"user": {"id": 7, "name": "Reviewer", "role": "recruiter"}},
            }
            request = Request(scope)
            judgment = {
                "verdict": "Potential match", "semantic_score": 80,
                "critical_gaps": [], "summary": "Relevant API work is evidenced.",
            }
            with patch.object(main, "DB_PATH", database), patch.object(
                main, "judge_candidate_for_requirement", return_value=judgment
            ):
                result = main.semantic_judge_match(1, request)
                check = sqlite3.connect(database)
                score, details_json = check.execute("SELECT score, match_details FROM matches WHERE id=1").fetchone()
                details = json.loads(details_json)
                check.close()

        self.assertEqual(result["rule_based_score"], 60)
        self.assertEqual(result["hybrid_score"], 72)
        self.assertEqual(score, 72)
        self.assertEqual(details["semantic_ai"]["verdict"], "Potential match")
        self.assertEqual(details["rule_based_overall_score"], 60)


if __name__ == "__main__":
    unittest.main()
