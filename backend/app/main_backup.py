import csv
import io
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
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

# Extra requirement columns (added automatically to older databases)
NEW_REQ_COLS = {
    "req_id": "TEXT DEFAULT ''",
    "max_experience_years": "INTEGER DEFAULT 0",
    "desirable_skills": "TEXT DEFAULT ''",
    "priority": "TEXT DEFAULT ''",
    "status": "TEXT DEFAULT ''",
    "education": "TEXT DEFAULT ''",
    "notice_period": "TEXT DEFAULT ''",
    "posted_date": "TEXT DEFAULT ''",
    "hiring_manager": "TEXT DEFAULT ''",
    "description": "TEXT DEFAULT ''",
}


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
        # older databases: add any requirement columns that are missing
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(requirements)")}
        if "customer" not in cols:
            conn.execute("ALTER TABLE requirements ADD COLUMN customer TEXT DEFAULT ''")
        for col, ddl in NEW_REQ_COLS.items():
            if col not in cols:
                conn.execute(f"ALTER TABLE requirements ADD COLUMN {col} {ddl}")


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
    skills: str = ""  # essential skills (used for matching)
    experience_years: int = 0  # minimum experience
    location: str = ""
    openings: int = 1
    req_id: str = ""
    max_experience_years: int = 0
    desirable_skills: str = ""
    priority: str = ""
    status: str = ""
    education: str = ""
    notice_period: str = ""
    posted_date: str = ""
    hiring_manager: str = ""
    description: str = ""


class RequirementUpdate(BaseModel):
    customer: str | None = None


class MatchUpdate(BaseModel):
    status: str | None = None  # pending | shortlisted | rejected
    notes: str | None = None


INSERT_REQ = (
    "INSERT INTO requirements (customer, title, skills, experience_years, location, openings, "
    "req_id, max_experience_years, desirable_skills, priority, status, education, "
    "notice_period, posted_date, hiring_manager, description) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)

REQ_COLUMNS = (
    "id, req_id, customer, title, skills, desirable_skills, experience_years, "
    "max_experience_years, location, openings, priority, status, education, "
    "notice_period, posted_date, hiring_manager, description"
)


def req_tuple(r: Requirement):
    return (
        r.customer.strip(), r.title, r.skills, r.experience_years, r.location, r.openings,
        r.req_id, r.max_experience_years, r.desirable_skills, r.priority, r.status,
        r.education, r.notice_period, r.posted_date, r.hiring_manager, r.description,
    )


# ---- BEGIN requirements import ------------------------------------------------
# Accepts the Excel/CSV layout: Req ID, Customer, Job Title, Location, Min Exp (yrs),
# Max Exp (yrs), Openings, Priority, Status, Essential Skills, Desirable Skills,
# Education, Notice Period, Posted Date, Hiring Manager, Job Description.
# The older layout (title, skills, experience_years, location, openings) still works.
# Header names are matched ignoring case, spaces and symbols.
REQ_ALIASES = {
    "req_id": ("reqid", "requirementid", "id"),
    "customer": ("customer", "client", "account"),
    "title": ("jobtitle", "title", "position", "role"),
    "location": ("location", "city"),
    "experience_years": ("minexpyrs", "minexp", "minexperience", "minimumexperience",
                         "experienceyears", "experience"),
    "max_experience_years": ("maxexpyrs", "maxexp", "maxexperience", "maximumexperience"),
    "openings": ("openings", "positions", "vacancies"),
    "priority": ("priority",),
    "status": ("status",),
    "skills": ("essentialskills", "skills", "mandatoryskills"),
    "desirable_skills": ("desirableskills", "niceskills", "optionalskills"),
    "education": ("education", "qualification"),
    "notice_period": ("noticeperiod", "notice"),
    "posted_date": ("posteddate", "date"),
    "hiring_manager": ("hiringmanager", "manager"),
    "description": ("jobdescription", "description", "jd"),
}
_ALIAS_TO_FIELD = {a: f for f, names in REQ_ALIASES.items() for a in names}


def _norm_header(h) -> str:
    return re.sub(r"[^a-z0-9]", "", str(h).lower())


def _text(v) -> str:
    return "" if v is None else str(v).strip()


def _int(v, label: str):
    """Whole number or None when blank. Accepts 5, 5.0, '5', '5 yrs', '5+'."""
    if v is None or str(v).strip() == "":
        return None
    m = re.match(r"^-?\d+(\.\d+)?", str(v).strip())
    if not m:
        raise ValueError(f"{label} must be a number (got '{v}')")
    return int(float(m.group(0)))


def _date_text(v) -> str:
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return _text(v)


def _skills_text(v) -> str:
    """Comma separated, trimmed, without duplicates."""
    seen, out = set(), []
    for s in re.split(r"[,;|\n]", _text(v)):
        s = s.strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return ", ".join(out)


def read_upload_rows(filename: str, content: bytes) -> list[dict]:
    """Return the rows of a .csv or .xlsx upload as dicts keyed by the header text."""
    name = (filename or "").lower()
    if name.endswith(".csv"):
        return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    if name.endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb["Requirements"] if "Requirements" in wb.sheetnames else wb.worksheets[0]
        data = list(ws.iter_rows(values_only=True))
        wb.close()
        if not data:
            raise ValueError("File is empty")
        headers = [_text(h) for h in data[0]]
        return [dict(zip(headers, r)) for r in data[1:]]
    raise ValueError("Upload a .csv or .xlsx file")


def parse_requirement_row(raw: dict) -> Requirement | None:
    """Convert one row to a Requirement. Returns None for blank rows, raises ValueError on bad data."""
    f = {}
    for header, value in raw.items():
        if header is None:
            continue
        field = _ALIAS_TO_FIELD.get(_norm_header(header))
        if field and (field not in f or _text(f[field]) == ""):
            f[field] = value
    if all(_text(v) == "" for v in raw.values()):
        return None

    problems = []
    title = _text(f.get("title"))
    if not title:
        problems.append("title is required")
    try:
        min_exp = _int(f.get("experience_years"), "Min Exp")
    except ValueError as e:
        problems.append(str(e))
        min_exp = None
    try:
        max_exp = _int(f.get("max_experience_years"), "Max Exp")
    except ValueError as e:
        problems.append(str(e))
        max_exp = None
    try:
        openings = _int(f.get("openings"), "Openings")
    except ValueError as e:
        problems.append(str(e))
        openings = None

    min_exp = min_exp or 0
    if min_exp < 0:
        problems.append("Min Exp cannot be negative")
    if max_exp is None:
        max_exp = min_exp
    if max_exp < min_exp:
        problems.append("Max Exp is lower than Min Exp")
    if problems:
        raise ValueError("; ".join(problems))

    return Requirement(
        customer=_text(f.get("customer")),
        title=title,
        skills=_skills_text(f.get("skills")),
        experience_years=min_exp,
        location=_text(f.get("location")),
        openings=max(1, openings or 1),
        req_id=_text(f.get("req_id")),
        max_experience_years=max_exp,
        desirable_skills=_skills_text(f.get("desirable_skills")),
        priority=_text(f.get("priority")),
        status=_text(f.get("status")),
        education=_text(f.get("education")),
        notice_period=_text(f.get("notice_period")),
        posted_date=_date_text(f.get("posted_date")),
        hiring_manager=_text(f.get("hiring_manager")),
        description=_text(f.get("description")),
    )
# ---- END requirements import --------------------------------------------------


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
            f"SELECT {REQ_COLUMNS} FROM requirements ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/requirements")
def create_requirement(req: Requirement):
    with db() as conn:
        conn.execute(INSERT_REQ, req_tuple(req))
    return req


@app.get("/api/requirements/{req_id}")
def get_requirement(req_id: int):
    """Full details of one requirement (including the job description)."""
    with db() as conn:
        row = conn.execute(f"SELECT {REQ_COLUMNS} FROM requirements WHERE id = ?", (req_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Requirement not found")
    return dict(row)


@app.get("/api/requirements/{req_id}/fit")
def requirement_fit(req_id: int):
    """Score ALL resumes against ONE requirement, best first (nothing is saved)."""
    with db() as conn:
        req = conn.execute("SELECT * FROM requirements WHERE id = ?", (req_id,)).fetchone()
        if not req:
            raise HTTPException(404, "Requirement not found")
        resumes = conn.execute("SELECT * FROM resumes").fetchall()

    results = []
    for r in resumes:
        m = score_match(req, r)
        results.append({
            "resume_id": r["id"],
            "filename": r["filename"],
            "name": r["name"],
            "email": r["email"],
            "phone": r["phone"],
            "experience_years": r["experience_years"],
            "score": m["score"],
            "skill_score": m["skill_score"],
            "exp_score": m["exp_score"],
            "loc_score": m["loc_score"],
            "matched_skills": m["matched"],
            "missing_skills": m["missing"],
        })
    results.sort(key=lambda x: -x["score"])

    return {
        "requirement": {
            "id": req["id"],
            "req_id": req["req_id"],
            "customer": req["customer"],
            "title": req["title"],
            "skills": req["skills"],
            "experience_years": req["experience_years"],
            "max_experience_years": req["max_experience_years"],
            "location": req["location"],
            "openings": req["openings"],
        },
        "results": results,
    }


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
        SELECT r.id, r.req_id, {CUSTOMER_NAME} AS customer, r.title, r.skills,
               r.desirable_skills, r.experience_years, r.max_experience_years,
               r.location, r.openings, r.priority, r.status,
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
    content = await file.read()
    try:
        rows = read_upload_rows(file.filename or "", content)
    except ValueError as e:
        raise HTTPException(400, str(e))

    with db() as conn:
        existing = {
            r[0] for r in conn.execute("SELECT req_id FROM requirements WHERE req_id != ''")
        }

    valid, errors, seen = [], [], set()
    for i, raw in enumerate(rows, start=2):  # row 1 is the header
        try:
            req = parse_requirement_row(raw)
            if req is None:  # blank row
                continue
            if req.req_id:
                if req.req_id in existing or req.req_id in seen:
                    raise ValueError(f"{req.req_id} already exists - skipped")
                seen.add(req.req_id)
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


@app.get("/api/resumes/{resume_id}")
def get_resume(resume_id: int):
    """Full details of one resume, including the extracted text."""
    with db() as conn:
        row = conn.execute(
            "SELECT id, filename, name, email, phone, experience_years, uploaded_at, "
            "primary_skill, secondary_skills, category, text FROM resumes WHERE id = ?",
            (resume_id,),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Resume not found")
    return dict(row)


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
            "req_id": r["req_id"],
            "customer": r["customer"],
            "title": r["title"],
            "location": r["location"],
            "required_experience": r["experience_years"],
            "max_experience": r["max_experience_years"],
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


# ---------- overall summary ----------
STRONG_SCORE, PARTIAL_SCORE = 70, 40


@app.get("/api/summary")
def overall_summary():
    """Overall picture: every resume scored against every requirement (nothing is saved)."""
    with db() as conn:
        reqs = conn.execute("SELECT * FROM requirements ORDER BY id").fetchall()
        resumes = conn.execute("SELECT * FROM resumes ORDER BY id").fetchall()
        decisions = {
            r["status"]: r["c"]
            for r in conn.execute("SELECT status, COUNT(*) AS c FROM matches GROUP BY status")
        }

    req_rows, pairs = [], []
    resume_best = {r["id"]: {"score": -1.0, "req": None, "strong": 0} for r in resumes}
    strong_pairs = partial_pairs = 0

    for q in reqs:
        best_score, best_resume, strong = -1.0, None, 0
        for r in resumes:
            sc = score_match(q, r)["score"]
            rb = resume_best[r["id"]]
            if sc >= STRONG_SCORE:
                strong += 1
                strong_pairs += 1
                rb["strong"] += 1
                pairs.append((sc, q, r))
            elif sc >= PARTIAL_SCORE:
                partial_pairs += 1
            if sc > best_score:
                best_score, best_resume = sc, r
            if sc > rb["score"]:
                rb["score"], rb["req"] = sc, q
        req_rows.append({
            "id": q["id"],
            "req_id": q["req_id"] or "",
            "customer": (q["customer"] or "").strip() or "Unassigned",
            "title": q["title"],
            "location": q["location"] or "",
            "openings": q["openings"],
            "experience_years": q["experience_years"],
            "max_experience_years": q["max_experience_years"],
            "best_resume_id": best_resume["id"] if best_resume else None,
            "best_name": (best_resume["name"] or best_resume["filename"]) if best_resume else "",
            "best_filename": best_resume["filename"] if best_resume else "",
            "best_score": max(best_score, 0.0),
            "strong": strong,
        })

    resume_rows = []
    for r in resumes:
        rb = resume_best[r["id"]]
        q = rb["req"]
        resume_rows.append({
            "id": r["id"],
            "name": r["name"] or r["filename"],
            "filename": r["filename"],
            "experience_years": r["experience_years"],
            "best_requirement_id": q["id"] if q else None,
            "best_req_code": (q["req_id"] or "") if q else "",
            "best_title": q["title"] if q else "",
            "best_customer": ((q["customer"] or "").strip() or "Unassigned") if q else "",
            "best_score": max(rb["score"], 0.0),
            "strong": rb["strong"],
        })

    def group(key):
        g = {}
        for x in req_rows:
            k = x[key] or "Unassigned"
            d = g.setdefault(k, {"name": k, "requirements": 0, "openings": 0, "covered": 0, "sum": 0.0})
            d["requirements"] += 1
            d["openings"] += x["openings"]
            d["covered"] += 1 if x["strong"] else 0
            d["sum"] += x["best_score"]
        out = [{
            "name": d["name"], "requirements": d["requirements"], "openings": d["openings"],
            "covered": d["covered"], "coverage_pct": round(d["covered"] / d["requirements"] * 100),
            "avg_best_score": round(d["sum"] / d["requirements"], 1),
        } for d in g.values()]
        return sorted(out, key=lambda x: (-x["requirements"], x["name"].lower()))

    # skills the requirements ask for, and how many resumes mention each
    demand, label = {}, {}
    for q in reqs:
        for sk in (q["skills"] or "").split(","):
            sk = sk.strip()
            if sk:
                demand[sk.lower()] = demand.get(sk.lower(), 0) + 1
                label.setdefault(sk.lower(), sk)
    texts = [(r["text"] or "").lower() for r in resumes]
    skills = sorted(
        ({"skill": label[k], "demand": d, "supply": sum(1 for t in texts if has_skill(k, t))}
         for k, d in demand.items()),
        key=lambda x: (-x["demand"], x["supply"], x["skill"].lower()),
    )

    pairs.sort(key=lambda p: -p[0])
    top_pairs = [{
        "score": sc, "requirement_id": q["id"], "req_code": q["req_id"] or "", "title": q["title"],
        "customer": (q["customer"] or "").strip() or "Unassigned",
        "resume_id": r["id"], "name": r["name"] or r["filename"], "filename": r["filename"],
    } for sc, q, r in pairs[:10]]

    n_req, n_res = len(req_rows), len(resume_rows)
    covered = sum(1 for x in req_rows if x["strong"])
    matched_res = sum(1 for x in resume_rows if x["strong"])
    return {
        "thresholds": {"strong": STRONG_SCORE, "partial": PARTIAL_SCORE},
        "totals": {
            "requirements": n_req,
            "openings": sum(x["openings"] for x in req_rows),
            "resumes": n_res,
            "pairs": n_req * n_res,
            "strong_pairs": strong_pairs,
            "partial_pairs": partial_pairs,
            "requirements_covered": covered,
            "requirements_uncovered": n_req - covered,
            "resumes_with_match": matched_res,
            "resumes_without_match": n_res - matched_res,
            "avg_best_score_requirement": round(sum(x["best_score"] for x in req_rows) / n_req, 1) if n_req else 0,
            "avg_best_score_resume": round(sum(x["best_score"] for x in resume_rows) / n_res, 1) if n_res else 0,
        },
        "decisions": {
            "shortlisted": decisions.get("shortlisted", 0),
            "rejected": decisions.get("rejected", 0),
            "pending": decisions.get("pending", 0),
        },
        "by_customer": group("customer"),
        "by_location": group("location"),
        "skills": skills,
        "requirements": req_rows,
        "resumes": resume_rows,
        "top_pairs": top_pairs,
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
