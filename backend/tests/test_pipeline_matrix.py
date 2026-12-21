import sqlite3
import tempfile
import unittest
import io
from pathlib import Path
from unittest.mock import patch

from starlette.datastructures import UploadFile
from starlette.requests import Request
from app import main


class PipelineMatrixTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.database = Path(self.temp_dir.name) / "matrix.db"
        conn = sqlite3.connect(self.database)
        conn.executescript("""
            CREATE TABLE requirements (
                id INTEGER PRIMARY KEY, req_id TEXT, title TEXT, customer TEXT, status TEXT,
                skills TEXT, desirable_skills TEXT, experience_years INTEGER, max_experience_years INTEGER,
                location TEXT, description TEXT, responsibilities TEXT, deliverables TEXT,
                acceptance_criteria TEXT, project_domain TEXT, education TEXT
            );
            CREATE TABLE resumes (
                id INTEGER PRIMARY KEY, filename TEXT, name TEXT, email TEXT, phone TEXT,
                experience_years INTEGER, text TEXT, primary_skill TEXT, secondary_skills TEXT,
                resume_hash TEXT DEFAULT '', uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                owner_vendor_id INTEGER
            );
            CREATE TABLE matches (
                id INTEGER PRIMARY KEY, requirement_id INTEGER, resume_id INTEGER, score REAL,
                skill_score REAL, exp_score REAL, loc_score REAL, matched_skills TEXT, missing_skills TEXT,
                status TEXT, notes TEXT, match_details TEXT, source TEXT, vendor_id INTEGER,
                submitted_by INTEGER, submitted_at TEXT, updated_at TEXT
            );
        """)
        conn.execute("INSERT INTO requirements (id,req_id,title,customer,status,skills) VALUES (1,'SOW_1','Python Engineer','Acme','open','Python')")
        conn.execute("INSERT INTO requirements (id,req_id,title,customer,status,skills) VALUES (2,'SOW_2','Closed Role','Acme','closed','Python')")
        conn.execute("INSERT INTO resumes (id,filename,name,email,experience_years,text) VALUES (1,'resume.pdf','=Candidate','candidate@example.com',4,'Python services')")
        conn.execute("INSERT INTO matches (id,requirement_id,resume_id,score,matched_skills,missing_skills,status,match_details,updated_at,vendor_id,source) VALUES (1,1,1,82,'[\"Python\"]','[]','shortlisted','{\"must_have_pass\":true}','2026-11-09 12:00:00',4,'vendor')")
        conn.commit()
        conn.close()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_matrix_and_pipeline_include_only_open_requirements(self):
        with patch.object(main, "DB_PATH", self.database):
            matrix = main.match_matrix()
            report = main.pipeline_report()
        self.assertEqual([item["req_id"] for item in matrix["requirements"]], ["SOW_1"])
        self.assertEqual(matrix["candidates"][0]["matches"]["1"]["score"], 82)
        self.assertEqual(report["open_requirements"], 1)
        self.assertEqual(report["pairs_evaluated"], 1)
        self.assertEqual(report["shortlisted"], 1)
        self.assertEqual(report["submitted"], 1)
        self.assertEqual(report["requirements"][0]["submitted"], 1)
        self.assertEqual(report["requirements"][0]["average_score"], 82)

    def test_csv_cells_are_safe_for_spreadsheet_formulas(self):
        self.assertEqual(main._csv_cell("=1+1"), "'=1+1")
        self.assertEqual(main._csv_cell("  @SUM(A1:A2)"), "'  @SUM(A1:A2)")
        self.assertEqual(main._csv_cell("Candidate Name"), "Candidate Name")

    def test_candidate_sheet_import_labels_structured_data_without_claiming_resume(self):
        conn = sqlite3.connect(self.database)
        conn.execute("""CREATE TABLE audit_log (
            id INTEGER PRIMARY KEY, user_id INTEGER, user_name TEXT, role TEXT, action TEXT, detail TEXT
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY, filename TEXT, name TEXT, email TEXT, phone TEXT,
            experience_years INTEGER, text TEXT, resume_hash TEXT DEFAULT '', uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.commit(); conn.close()
        request = Request({"type":"http","method":"POST","path":"/api/resumes/import-sheet","headers":[],
                          "query_string":b"","scheme":"http","server":("test",80),"client":("test",1),
                          "state":{"user":{"id":1,"name":"Recruiter","role":"recruiter"}}})
        upload = UploadFile(filename="candidates.csv", file=io.BytesIO(
            b"Candidate Name,Email,Experience,Primary Skills,Current Title\nAsha Kumar,asha@example.com,4,Python; FastAPI,Backend Engineer\n"
        ))
        with patch.object(main, "DB_PATH", self.database):
            result = main.import_candidate_sheet(request, upload)
            conn = sqlite3.connect(self.database)
            row = conn.execute("SELECT filename,text FROM resumes WHERE email='asha@example.com'").fetchone()
            conn.close()
        self.assertEqual(result["added"], 1)
        self.assertIn("candidate-sheet-", row[0])
        self.assertIn("Resume document was not supplied", row[1])
        self.assertIn("Python, FastAPI", row[1])


if __name__ == "__main__":
    unittest.main()
