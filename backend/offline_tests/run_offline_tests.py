"""Runs the TalentFlow backend tests WITHOUT FastAPI installed and WITHOUT touching your real database.

It copies backend/app into a temporary folder, runs every suite there (each in a fresh database) and deletes the
folder afterwards. Usage, from the backend folder:   python offline_tests\\run_offline_tests.py
"""
import os, re, shutil, sqlite3, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
SUITES = ["test_auth.py", "test_merge.py", "test_router.py", "test_scorecards.py", "test_roles.py"]
OLD_DB = """
CREATE TABLE requirements (id INTEGER PRIMARY KEY AUTOINCREMENT, customer TEXT DEFAULT '', title TEXT NOT NULL, skills TEXT DEFAULT '', experience_years INTEGER DEFAULT 0, location TEXT DEFAULT '', openings INTEGER DEFAULT 1);
CREATE TABLE resumes (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT NOT NULL, name TEXT DEFAULT '', email TEXT DEFAULT '', phone TEXT DEFAULT '', experience_years INTEGER DEFAULT 0, text TEXT DEFAULT '', uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP, primary_skill TEXT DEFAULT '', secondary_skills TEXT DEFAULT '', category TEXT DEFAULT '', profile_set INTEGER DEFAULT 0);
CREATE TABLE matches (id INTEGER PRIMARY KEY AUTOINCREMENT, requirement_id INTEGER NOT NULL REFERENCES requirements(id) ON DELETE CASCADE, resume_id INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE, score REAL DEFAULT 0, skill_score REAL DEFAULT 0, exp_score REAL DEFAULT 0, loc_score REAL DEFAULT 0, matched_skills TEXT DEFAULT '[]', missing_skills TEXT DEFAULT '[]', status TEXT DEFAULT 'pending', notes TEXT DEFAULT '', UNIQUE (requirement_id, resume_id));
INSERT INTO requirements (title, skills) VALUES ('Legacy requirement','Java');
INSERT INTO resumes (filename, name, text) VALUES ('old.pdf','Old Candidate','Java developer');
INSERT INTO matches (requirement_id, resume_id, score, status) VALUES (1,1,80,'shortlisted');
"""

def main() -> int:
    work = tempfile.mkdtemp(prefix="talentflow_tests_")
    try:
        shutil.copytree(os.path.join(BACKEND, "app"), os.path.join(work, "app"),
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        total_fail = 0
        print(f"Working in a temporary copy: {work}\n(your talentflow.db is not used)\n")
        for suite in SUITES:
            for leftover in ("talentflow.db", ".secret_key"):
                if os.path.exists(os.path.join(work, leftover)):
                    os.remove(os.path.join(work, leftover))
            if suite == "test_roles.py":  # this suite starts from a database in the OLD format to prove the upgrade works
                con = sqlite3.connect(os.path.join(work, "talentflow.db")); con.executescript(OLD_DB); con.commit(); con.close()
            out = subprocess.run([sys.executable, os.path.join(HERE, suite)], cwd=work, capture_output=True, text=True).stdout
            passed, failed = len(re.findall(r"^PASS", out, re.M)), re.findall(r"^FAIL (.*)$", out, re.M)
            crashed = ("Traceback" in out) or (passed + len(failed) == 0)
            status = "OK" if not failed and not crashed else "FAILED"
            print(f"  {suite:<22} {passed:>3} checks passed   {status}")
            for f in failed:
                print(f"      FAIL: {f}")
            if crashed:
                print("      the suite did not run to the end:\n" + "\n".join("      " + l for l in out.splitlines()[-6:]))
            total_fail += len(failed) + (1 if crashed else 0)
        print("\nALL SUITES PASSED" if total_fail == 0 else f"\n{total_fail} problem(s) found")
        return 0 if total_fail == 0 else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)

if __name__ == "__main__":
    sys.exit(main())
