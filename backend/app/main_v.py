import csv
import io
import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from openpyxl import load_workbook
from pydantic import BaseModel

from app.profiles import router as profiles_router
from app.resume_parser import extract_text, parse_resume

DB_PATH = Path(__file__).resolve().parent.parent / "talentflow.db"

# Matching weights (must add up to 1.0)
W_SKILLS, W_EXP, W_LOC = 0.7, 0.2, 0.1


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS requirements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer TEXT DEFAULT '',
                title TEXT NOT NULL,
                skills TEXT DEFAULT '',
                experience_years INTEGER DEFAULT 0,
                location TEXT DEFAULT '',
                openings INTEGER DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS resumes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                name TEXT DEFAULT '',
                email TEXT DEFAULT '',
                phone TEXT DEFAULT '',
                experience_years INTEGER DEFAULT 0,
                text TEXT DEFAULT '',
                uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                primary_skill TEXT DEFAULT '',
                secondary_skills TEXT DEFAULT '',
                category TEXT DEFAULT '',
                profile_set INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS matches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                requirement_id INTEGER NOT NULL REFERENCES requirements(id) ON DELETE CASCADE,
                resume_id INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
                score REAL DEFAULT 0,
                skill_score REAL DEFAULT 0,
                exp_score REAL DEFAULT 0,
                loc_score REAL DEFAULT 0,
                matched_skills TEXT DEFAULT '[]',
                missing_skills TEXT DEFAULT '[]',
                status TEXT DEFAULT 'pending',
                notes TEXT DEFAULT '',
                UNIQUE (requirement_id, resume_id)
            );
            """
        )
        # older databases: add the customer column to requirements
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(requirements)")}
        if "customer" not in cols:
            conn.execute("ALTER TABLE requirements ADD COLUMN customer TEXT DEFAULT ''")


init_db()

app = FastAPI(title="TalentFlow API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200", "http://127.0.0.1:4200"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(profiles_router)


# ---------- models ----------
class Requirement(BaseModel):
    customer: str = ""
    title: str
    skills: str = ""
    experience_years: int = 0
    location: str = ""
    openings: int = 1


class RequirementUpdate(BaseModel):
    customer: str | None = None


class MatchUpdate(BaseModel):
    status: str | None = None  # pending | shortlisted | rejected
    notes: str | None = None


INSERT_REQ = (
    "INSERT INTO requirements (customer, title, skills, experience_years, location, openings) "
    "VALUES (?, ?, ?, ?, ?, ?)"
)


def req_tuple(r: Requirement):
    return (r.customer.strip(), r.title, r.skills, r.experience_years, r.location, r.openings)


# ---------- scoring ----------
def has_skill(skill: str, text_lower: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(skill) + r"(?!\w)", text_lower) is not None


def score_match(req: sqlite3.Row, resume: sqlite3.Row) -> dict:
    text = (resume["text"] or "").lower()
    skills = [s.strip().lower() for s in (req["skills"] or "").split(",") if s.strip()]
    matched = [s for s in skills if has_skill(s, text)]
    missing = [s for s in skills if s not in matched]

    skill_score = (len(matched) / len(skills) * 100) if skills else 0.0
    required = req["experience_years"] or 0
    exp_score = min(resume["experience_years"] / required, 1) * 100 if required else 100.0
    loc = (req["location"] or "").strip().lower()
    loc_score = 100.0 if (not loc or loc in text) else 0.0

    total = skill_score * W_SKILLS + exp_score * W_EXP + loc_score * W_LOC
    return {
        "score": round(total, 1),
        "skill_score": round(skill_score, 1),
        "exp_score": round(exp_score, 1),
        "loc_score": round(loc_score, 1),
        "matched": matched,
        "missing": missing,
    }


# ---------- general ----------
@app.get("/")
def root():
    return {"message": "TalentFlow API is running"}


@app.get("/api/dashboard/stats")
def stats():
    with db() as conn:
        count = lambda t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        return {
            "requirements": count("requirements"),
            "resumes": count("resumes"),
            "matches": count("matches"),
            "interviews": 0,  # no Interviews screen yet
        }


# ---------- requirements ----------
@app.get("/api/requirements")
def list_requirements():
    with db() as conn:
        rows = conn.execute(
            "SELECT id, customer, title, skills, experience_years, location, openings "
            "FROM requirements ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/requirements")
def create_requirement(req: Requirement):
    with db() as conn:
        conn.execute(INSERT_REQ, req_tuple(req))
    return req


@app.patch("/api/requirements/{req_id}")
def update_requirement(req_id: int, body: RequirementUpdate):
    with db() as conn:
        if body.customer is not None:
            conn.execute("UPDATE requirements SET customer = ? WHERE id = ?", (body.customer.strip(), req_id))
    return {"updated": req_id}


CUSTOMER_NAME = "(CASE WHEN TRIM(r.customer) = '' THEN 'Unassigned' ELSE TRIM(r.customer) END)"


# ---------- customers ----------
@app.get("/api/customers")
def list_customers():
    """Customer cards: name, number of requirements and total openings."""
    with db() as conn:
        rows = conn.execute(
            f"""
            SELECT {CUSTOMER_NAME} AS name, COUNT(*) AS requirements,
                   COALESCE(SUM(r.openings), 0) AS openings
            FROM requirements r
            GROUP BY {CUSTOMER_NAME}
            ORDER BY requirements DESC, name COLLATE NOCASE
            """
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/customers/requirements")
def customer_requirements(name: str = ""):
    """All requirements of one customer (or of everyone when name is empty)."""
    sql = f"""
        SELECT r.id, {CUSTOMER_NAME} AS customer, r.title, r.skills, r.experience_years,
               r.location, r.openings,
               (SELECT COUNT(*) FROM matches m WHERE m.requirement_id = r.id) AS candidates,
               (SELECT COUNT(*) FROM matches m
                 WHERE m.requirement_id = r.id AND m.status = 'shortlisted') AS shortlisted,
               (SELECT MAX(score) FROM matches m WHERE m.requirement_id = r.id) AS best_score
        FROM requirements r
    """
    with db() as conn:
        if name:
            rows = conn.execute(sql + f" WHERE {CUSTOMER_NAME} = ? ORDER BY r.id DESC", (name,)).fetchall()
        else:
            rows = conn.execute(sql + " ORDER BY customer COLLATE NOCASE, r.id DESC").fetchall()
    return [dict(r) for r in rows]


@app.post("/api/requirements/upload")
async def upload_requirements(file: UploadFile = File(...)):
    name = (file.filename or "").lower()
    content = await file.read()

    if name.endswith(".csv"):
        rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    elif name.endswith(".xlsx"):
        ws = load_workbook(io.BytesIO(content), read_only=True).active
        data = list(ws.iter_rows(values_only=True))
        if not data:
            raise HTTPException(400, "File is empty")
        headers = [str(h).strip() for h in data[0]]
        rows = [dict(zip(headers, r)) for r in data[1:]]
    else:
        raise HTTPException(400, "Upload a .csv or .xlsx file")

    valid, errors = [], []
    for i, raw in enumerate(rows, start=2):  # row 1 is the header
        r = {str(k).strip().lower(): v for k, v in raw.items() if k}
        try:
            req = Requirement(
                customer=str(r.get("customer") or "").strip(),
                title=str(r.get("title") or "").strip(),
                skills=str(r.get("skills") or ""),
                experience_years=int(r.get("experience_years") or 0),
                location=str(r.get("location") or ""),
                openings=int(r.get("openings") or 1),
            )
            if not req.title:
                raise ValueError("title is required")
            valid.append(req_tuple(req))
        except Exception as e:
            errors.append(f"Row {i}: {e}")

    with db() as conn:
        conn.executemany(INSERT_REQ, valid)
    return {"added": len(valid), "errors": errors}


# ---------- resumes ----------
@app.get("/api/resumes")
def list_resumes():
    with db() as conn:
        rows = conn.execute(
            "SELECT id, filename, name, email, phone, experience_years, uploaded_at "
            "FROM resumes ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/resumes/upload")
async def upload_resumes(files: list[UploadFile] = File(...)):
    added, errors = 0, []
    with db() as conn:
        for f in files:
            try:
                text = extract_text(f.filename or "", await f.read())
                if not text.strip():
                    raise ValueError("no readable text (scanned PDF?)")
                p = parse_resume(f.filename or "resume", text)
                conn.execute(
                    "INSERT INTO resumes (filename, name, email, phone, experience_years, text) "
                    "VALUES (:filename, :name, :email, :phone, :experience_years, :text)",
                    p,
                )
                added += 1
            except Exception as e:
                errors.append(f"{f.filename}: {e}")
    return {"added": added, "errors": errors}


@app.delete("/api/resumes/{resume_id}")
def delete_resume(resume_id: int):
    with db() as conn:
        conn.execute("DELETE FROM resumes WHERE id = ?", (resume_id,))
    return {"deleted": resume_id}


@app.get("/api/resumes/{resume_id}/fit")
def resume_fit(resume_id: int):
    """Score one resume against every requirement (nothing is saved)."""
    with db() as conn:
        resume = conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()
        if not resume:
            raise HTTPException(404, "Resume not found")
        reqs = conn.execute("SELECT * FROM requirements").fetchall()

    results = []
    for r in reqs:
        m = score_match(r, resume)
        results.append({
            "requirement_id": r["id"],
            "title": r["title"],
            "location": r["location"],
            "required_experience": r["experience_years"],
            "openings": r["openings"],
            "score": m["score"],
            "skill_score": m["skill_score"],
            "exp_score": m["exp_score"],
            "loc_score": m["loc_score"],
            "matched_skills": m["matched"],
            "missing_skills": m["missing"],
        })
    results.sort(key=lambda x: -x["score"])

    return {
        "resume": {
            "id": resume["id"],
            "name": resume["name"],
            "email": resume["email"],
            "phone": resume["phone"],
            "experience_years": resume["experience_years"],
        },
        "results": results,
    }


# ---------- matches ----------
@app.post("/api/matches/run/{requirement_id}")
def run_matching(requirement_id: int):
    with db() as conn:
        req = conn.execute("SELECT * FROM requirements WHERE id = ?", (requirement_id,)).fetchone()
        if not req:
            raise HTTPException(404, "Requirement not found")
        resumes = conn.execute("SELECT * FROM resumes").fetchall()
        for r in resumes:
            m = score_match(req, r)
            # Upsert keeps any review status and notes already set
            conn.execute(
                """
                INSERT INTO matches (requirement_id, resume_id, score, skill_score, exp_score,
                                     loc_score, matched_skills, missing_skills)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (requirement_id, resume_id) DO UPDATE SET
                    score = excluded.score,
                    skill_score = excluded.skill_score,
                    exp_score = excluded.exp_score,
                    loc_score = excluded.loc_score,
                    matched_skills = excluded.matched_skills,
                    missing_skills = excluded.missing_skills
                """,
                (requirement_id, r["id"], m["score"], m["skill_score"], m["exp_score"],
                 m["loc_score"], json.dumps(m["matched"]), json.dumps(m["missing"])),
            )
    return {"matched": len(resumes)}


@app.get("/api/matches")
def list_matches(requirement_id: int):
    with db() as conn:
        rows = conn.execute(
            """
            SELECT m.id, m.requirement_id, m.resume_id, m.score, m.skill_score, m.exp_score,
                   m.loc_score, m.matched_skills, m.missing_skills, m.status, m.notes,
                   r.name AS candidate, r.email, r.phone, r.experience_years AS resume_experience
            FROM matches m JOIN resumes r ON r.id = m.resume_id
            WHERE m.requirement_id = ?
            ORDER BY m.score DESC
            """,
            (requirement_id,),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["matched_skills"] = json.loads(d["matched_skills"])
        d["missing_skills"] = json.loads(d["missing_skills"])
        out.append(d)
    return out


@app.patch("/api/matches/{match_id}")
def update_match(match_id: int, body: MatchUpdate):
    if body.status and body.status not in ("pending", "shortlisted", "rejected"):
        raise HTTPException(400, "Invalid status")
    with db() as conn:
        if body.status is not None:
            conn.execute("UPDATE matches SET status = ? WHERE id = ?", (body.status, match_id))
        if body.notes is not None:
            conn.execute("UPDATE matches SET notes = ? WHERE id = ?", (body.notes, match_id))
    return {"updated": match_id}


@app.get("/api/matches/summary")
def match_summary(requirement_id: int):
    with db() as conn:
        rows = conn.execute(
            "SELECT score, status, missing_skills FROM matches WHERE requirement_id = ?",
            (requirement_id,),
        ).fetchall()
    missing_count: dict[str, int] = {}
    for r in rows:
        for s in json.loads(r["missing_skills"]):
            missing_count[s] = missing_count.get(s, 0) + 1
    top = sorted(missing_count.items(), key=lambda x: -x[1])[:5]
    n = len(rows)
    return {
        "total": n,
        "shortlisted": sum(1 for r in rows if r["status"] == "shortlisted"),
        "rejected": sum(1 for r in rows if r["status"] == "rejected"),
        "pending": sum(1 for r in rows if r["status"] == "pending"),
        "avg_score": round(sum(r["score"] for r in rows) / n, 1) if n else 0,
        "strong_matches": sum(1 for r in rows if r["score"] >= 70),
        "top_missing": [{"skill": s, "count": c} for s, c in top],
    }
