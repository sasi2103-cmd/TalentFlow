import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from openpyxl import load_workbook
from pydantic import BaseModel
from app.sow_parser import parse_sow_document

from app import auth as authlib
from app.profiles import router as profiles_router
from app.interview import build_interview
from app.resume_parser import extract_text, parse_resume
from app.matching_engine import score_advanced_match
from app.routers.skill_matrix import router as skill_matrix_router
from app.local_ai import analyze_jd_with_ollama, ollama_model, provider_mode
try:
    from app.semantic_judge import judge_candidate_for_requirement, semantic_ai_status
except Exception:  # Keep rule-based TalentFlow available if semantic module dependencies are absent.
    judge_candidate_for_requirement = None
    semantic_ai_status = None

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
    "source_document": "TEXT DEFAULT ''",
    "project_domain": "TEXT DEFAULT ''",
    "duration_months": "INTEGER DEFAULT 0",
    "grade": "TEXT DEFAULT ''",
    "deliverables": "TEXT DEFAULT ''",
    "responsibilities": "TEXT DEFAULT ''",
    "acceptance_criteria": "TEXT DEFAULT ''",
    "education_experience_requirements": "TEXT DEFAULT ''",
    "document_hash": "TEXT DEFAULT ''",
    "revision_of": "INTEGER DEFAULT 0",
    "revision_number": "INTEGER DEFAULT 1",
    "analysis_json": "TEXT DEFAULT '{}'",
}


_DATA_VERSION = [0]  # bumped whenever requirements, resumes or matches change (used by the summary cache)


@contextmanager
def db(track: bool = True):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    start = conn.total_changes
    try:
        yield conn
        conn.commit()
        if track and conn.total_changes > start:
            _DATA_VERSION[0] += 1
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

        # accounts and roles
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS vendors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                contact_email TEXT DEFAULT '',
                active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin', 'recruiter', 'candidate', 'vendor')),
                vendor_id INTEGER REFERENCES vendors(id),
                active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                last_login TEXT
            );
            """
        )
        # vendor submissions and profile review
        mcols = {r["name"] for r in conn.execute("PRAGMA table_info(matches)")}
        for col, ddl in {"source": "TEXT DEFAULT 'recruiter'", "vendor_id": "INTEGER", "submitted_by": "INTEGER",
                         "submitted_at": "TEXT", "updated_at": "TEXT", "feedback": "TEXT DEFAULT ''",
                         "match_details": "TEXT DEFAULT '{}'"}.items():
            if col not in mcols:
                conn.execute(f"ALTER TABLE matches ADD COLUMN {col} {ddl}")
        rcols = {r["name"] for r in conn.execute("PRAGMA table_info(resumes)")}
        for col in ("owner_vendor_id", "uploaded_by"):
            if col not in rcols:
                conn.execute(f"ALTER TABLE resumes ADD COLUMN {col} INTEGER")
        if "resume_hash" not in rcols:
            conn.execute("ALTER TABLE resumes ADD COLUMN resume_hash TEXT DEFAULT ''")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_resumes_email ON resumes(email)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_resumes_phone ON resumes(phone)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_resumes_hash ON resumes(resume_hash)")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id INTEGER NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
                author_id INTEGER,
                author_name TEXT DEFAULT '',
                author_role TEXT DEFAULT '',
                body TEXT NOT NULL,
                visibility TEXT DEFAULT 'internal',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                at TEXT DEFAULT CURRENT_TIMESTAMP,
                user_id INTEGER,
                user_name TEXT DEFAULT '',
                role TEXT DEFAULT '',
                action TEXT NOT NULL,
                detail TEXT DEFAULT ''
            );
            """
        )
        seed_demo_users(conn)


DEMO_USERS = [
    ("Admin User", "admin@talentflow.local", "Admin@123", "admin", None),
    ("Recruiter User", "recruiter@talentflow.local", "Recruiter@123", "recruiter", None),
    ("Candidate User", "candidate@talentflow.local", "Candidate@123", "candidate", None),
    ("Vendor User", "vendor@talentflow.local", "Vendor@123", "vendor", "Demo Vendor"),
]


def seed_demo_users(conn):
    """First start only: create one demo account per role (set TALENTFLOW_SEED_DEMO=0 to skip)."""
    if os.environ.get("TALENTFLOW_SEED_DEMO", "1") == "0":
        return
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        return
    for name, email, password, role, vendor in DEMO_USERS:
        vendor_id = None
        if vendor:
            conn.execute("INSERT OR IGNORE INTO vendors (name, contact_email) VALUES (?, ?)", (vendor, email))
            vendor_id = conn.execute("SELECT id FROM vendors WHERE name = ?", (vendor,)).fetchone()[0]
        conn.execute(
            "INSERT INTO users (email, name, password_hash, role, vendor_id) VALUES (?, ?, ?, ?, ?)",
            (email, name, authlib.hash_password(password), role, vendor_id),
        )
    print("[TalentFlow] Demo accounts created (change these passwords before real use):")
    for _, email, password, role, _ in DEMO_USERS:
        print(f"    {role:<10} {email}  /  {password}")


init_db()

# ---------- authentication ----------
# Off by default so the current screens keep working. Switch on with:  $env:TALENTFLOW_AUTH = "on"
AUTH_ENABLED = os.environ.get("TALENTFLOW_AUTH", "off").strip().lower() in ("on", "1", "true", "yes")
SECRET = authlib.load_secret(Path(__file__).resolve().parent.parent / ".secret_key")
limiter = authlib.LoginLimiter()
AUTH_OFF_USER = {"id": 0, "name": "Authentication off", "email": "", "role": "admin", "vendor_id": None,
                 "vendor_name": None, "active": 1}
print(f"[TalentFlow] Authentication is {'ON' if AUTH_ENABLED else 'OFF (set TALENTFLOW_AUTH=on to enforce logins)'}")


def _user_by_id(user_id: int):
    with db() as conn:
        row = conn.execute(
            "SELECT u.id, u.name, u.email, u.role, u.vendor_id, u.active, v.name AS vendor_name "
            "FROM users u LEFT JOIN vendors v ON v.id = u.vendor_id WHERE u.id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


def enforce_auth(request: Request):
    """Runs before every request: checks the token and that the role may use this URL."""
    request.state.user = None
    if request.method == "OPTIONS":  # browser pre-flight
        return
    rule = authlib.rule_for(request.url.path)
    if rule == authlib.PUBLIC:
        return
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else ""
    payload = authlib.read_token(SECRET, token)
    user = _user_by_id(payload["uid"]) if payload else None
    if user and not user["active"]:
        user = None
    if not AUTH_ENABLED:  # nothing is blocked, but a signed-in person is still recognised
        request.state.user = user or AUTH_OFF_USER
        return
    if not user:
        raise HTTPException(401, "Please sign in again")
    if rule != authlib.ANY and user["role"] not in rule:
        raise HTTPException(403, "Your role cannot open this")
    request.state.user = user

app = FastAPI(title="TalentFlow API", dependencies=[Depends(enforce_auth)])

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200", "http://127.0.0.1:4200"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(profiles_router)
app.include_router(skill_matrix_router)


STATUSES = ("pending", "screening", "shortlisted", "interview", "offered", "placed", "on_hold", "rejected", "withdrawn")
OPEN_REQUIREMENT_STATUSES = ("", "open", "urgent")


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())


def audit(user, action: str, detail: str = ""):
    """Writes one line to the audit trail. Call it after the main database block has finished."""
    u = user or {}
    with db(False) as conn:  # audit lines do not change any data the summary depends on
        conn.execute(
            "INSERT INTO audit_log (user_id, user_name, role, action, detail) VALUES (?, ?, ?, ?, ?)",
            (u.get("id"), u.get("name", ""), u.get("role", ""), action, detail[:500]),
        )


# ---------- account models ----------
class LoginIn(BaseModel):
    email: str
    password: str
    role: str | None = None  # the sign-in card the person chose


class RegisterIn(BaseModel):
    name: str
    email: str
    password: str


class UserCreate(BaseModel):
    name: str
    email: str
    password: str
    role: str
    vendor_id: int | None = None


class UserPatch(BaseModel):
    name: str | None = None
    role: str | None = None
    active: bool | None = None
    password: str | None = None  # admin password reset
    vendor_id: int | None = None


class PasswordChange(BaseModel):
    old_password: str
    new_password: str


class VendorCreate(BaseModel):
    name: str
    contact_email: str = ""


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
    source_document: str = ""
    project_domain: str = ""
    duration_months: int = 0
    grade: str = ""
    deliverables: str = ""
    responsibilities: str = ""
    acceptance_criteria: str = ""
    education_experience_requirements: str = ""
    document_hash: str = ""
    revision_of: int = 0
    revision_number: int = 1
    analysis_json: str = ""


class RequirementUpdate(BaseModel):
    customer: str | None = None


class RequirementDuplicateCheck(BaseModel):
    req_id: str = ""
    customer: str = ""
    source_document: str = ""
    document_hash: str = ""


class ReviewedRequirementSave(BaseModel):
    requirement: Requirement
    decision: str = "create"  # create | skip | update | revision
    existing_id: int | None = None


class MatchUpdate(BaseModel):
    status: str | None = None  # see STATUSES
    notes: str | None = None  # internal notes
    feedback: str | None = None  # visible to the vendor who submitted the profile


class CommentIn(BaseModel):
    body: str
    visibility: str = "internal"  # internal | vendor


class ReviewCreate(BaseModel):
    requirement_id: int
    resume_id: int


class SubmitIn(BaseModel):
    requirement_id: int
    resume_ids: list[int]


INSERT_REQ = (
    "INSERT INTO requirements (customer, title, skills, experience_years, location, openings, "
    "req_id, max_experience_years, desirable_skills, priority, status, education, "
    "notice_period, posted_date, hiring_manager, description, source_document, project_domain, "
    "duration_months, grade, deliverables, responsibilities, acceptance_criteria, education_experience_requirements, "
    "document_hash, revision_of, revision_number, analysis_json) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)

REQ_COLUMNS = (
    "id, req_id, customer, title, skills, desirable_skills, experience_years, "
    "max_experience_years, location, openings, priority, status, education, "
    "notice_period, posted_date, hiring_manager, description, source_document, project_domain, "
    "duration_months, grade, deliverables, responsibilities, acceptance_criteria, education_experience_requirements, "
    "document_hash, revision_of, revision_number, analysis_json"
)


def req_tuple(r: Requirement):
    return (
        r.customer.strip(), r.title, r.skills, r.experience_years, r.location, r.openings,
        r.req_id, r.max_experience_years, r.desirable_skills, r.priority, r.status,
        r.education, r.notice_period, r.posted_date, r.hiring_manager, r.description,
        r.source_document, r.project_domain, r.duration_months, r.grade, r.deliverables,
        r.responsibilities, r.acceptance_criteria, r.education_experience_requirements,
        r.document_hash, r.revision_of, r.revision_number, r.analysis_json,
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




# ---------- integrated local AI workflow ----------
AI_MAX_PAIRS_PER_UPLOAD = max(1, int(os.getenv("TALENTFLOW_AI_MAX_PAIRS_PER_UPLOAD", "10")))
AI_MIN_RULE_SCORE = max(0, min(100, int(os.getenv("TALENTFLOW_AI_MIN_RULE_SCORE", "35"))))


def _requirement_jd_text(req) -> str:
    if isinstance(req, dict):
        get = lambda k, d="": req.get(k, d)
    elif hasattr(req, "model_dump"):
        values = req.model_dump()
        get = lambda k, d="": values.get(k, d)
    else:
        get = lambda k, d="": req[k] if k in req.keys() else d
    parts = [
        get("title", ""), get("description", ""), get("skills", ""),
        get("desirable_skills", ""), get("responsibilities", ""),
        get("deliverables", ""), get("acceptance_criteria", ""),
        get("education_experience_requirements", ""), get("education", ""),
    ]
    return "\n".join(str(x or "").strip() for x in parts if str(x or "").strip())


def _apply_jd_ai_analysis(req: Requirement, raw_text: str = "") -> dict:
    """Analyse once; reuse validated draft analysis when the recruiter saves it."""
    # parse-document already performed extraction. save-reviewed/create must not
    # spend another Ollama call or replace the recruiter-reviewed skill lists.
    existing_json = str(getattr(req, "analysis_json", "") or "").strip()
    if existing_json:
        try:
            cached = json.loads(existing_json)
            if isinstance(cached, dict) and cached.get("skills") and cached.get("analysis_status") in {"completed", "completed_with_rules"}:
                return {"status": "reused", "provider": cached.get("provider"), "model": cached.get("model"),
                        "mandatory_skills": [x.get("skill_name") for x in cached.get("skills", []) if x.get("importance") == "Mandatory"],
                        "desirable_skills": [x.get("skill_name") for x in cached.get("skills", []) if x.get("importance") == "Desirable"],
                        "notes": cached.get("notes", []), "reused_analysis": True}
        except (TypeError, ValueError):
            pass
    jd_text = (raw_text or _requirement_jd_text(req)).strip()
    if not jd_text:
        return {"status": "skipped", "reason": "No job-description text was available."}

    analysis = analyze_jd_with_ollama(jd_text, timeout=300.0)
    if not analysis:
        try:
            from app.local_ai import get_last_ai_error
            reason = get_last_ai_error() or "Ollama returned no valid analysis."
        except Exception:
            reason = "Ollama returned no valid analysis."
        mandatory_rules = [x.strip() for x in str(req.skills or "").split(",") if x.strip()]
        desirable_rules = [x.strip() for x in str(req.desirable_skills or "").split(",") if x.strip()]
        rules_status = "completed_with_rules" if (mandatory_rules or desirable_rules) else "fallback"
        req.analysis_json = json.dumps({
            "status": "fallback", "provider": "ollama", "model": ollama_model(),
            "reason": reason, "mandatory_skills": mandatory_rules,
            "desirable_skills": desirable_rules, "analysis_status": rules_status,
        }, ensure_ascii=False)
        return {"status": rules_status, "reason": reason,
                "mandatory_skills": mandatory_rules, "desirable_skills": desirable_rules}

    mandatory = [x["skill_name"] for x in analysis["skills"] if x.get("importance") == "Mandatory"]
    desirable = [x["skill_name"] for x in analysis["skills"] if x.get("importance") == "Desirable"]

    def merge(existing, additions):
        out, seen = [], set()
        values = _skills_text(existing).replace(";", ",").split(",")
        for item in [*values, *additions]:
            item = str(item or "").strip()
            key = item.casefold()
            if item and key not in seen:
                seen.add(key)
                out.append(item)
        return ", ".join(out)

    # Keep recruiter-entered skills and append AI-discovered skills in their correct bucket.
    req.skills = merge(req.skills, mandatory)
    req.desirable_skills = merge(req.desirable_skills, desirable)
    if not req.experience_years and analysis.get("experience_years"):
        req.experience_years = analysis["experience_years"]
    if not getattr(req, "max_experience_years", 0) and analysis.get("max_experience_years"):
        req.max_experience_years = analysis["max_experience_years"]
    if not req.education and analysis.get("education"):
        req.education = analysis["education"]

    analysis["status"] = "completed"
    analysis["mandatory_skills"] = mandatory
    analysis["desirable_skills"] = desirable
    analysis["optional_skills"] = desirable  # backwards compatibility with existing UI/API consumers
    req.analysis_json = json.dumps(analysis, ensure_ascii=False)
    return {
        "status": "completed", "provider": analysis.get("provider"), "model": analysis.get("model"),
        "mandatory_skills": mandatory, "desirable_skills": desirable,
        "notes": analysis.get("notes", []),
    }


def _semantic_judge(req, resume) -> dict:
    if judge_candidate_for_requirement is None:
        raise RuntimeError("semantic_judge module could not be loaded")
    r = dict(req) if not isinstance(req, dict) else req
    c = dict(resume) if not isinstance(resume, dict) else resume
    req_obj = SimpleNamespace(
        job_title=r.get("title", ""),
        customer_skills_text=r.get("skills", ""),
        job_description="\n".join(str(r.get(k) or "") for k in
            ("description", "responsibilities", "deliverables", "acceptance_criteria")),
        analysis_json=r.get("analysis_json", "") or "{}",
    )
    cand_obj = SimpleNamespace(
        current_title=c.get("primary_skill", "") or "",
        skills_text=", ".join(x for x in (c.get("primary_skill", ""), c.get("secondary_skills", "")) if x),
        resume_text=c.get("text", "") or "",
        candidate_name=c.get("name", "") or c.get("filename", ""),
    )
    return judge_candidate_for_requirement(req_obj, cand_obj)


def _evaluate_and_store_pair(conn, req, resume, base_match=None) -> dict:
    """Persist rule score and optional semantic judgment without changing recruiter workflow fields."""
    m = base_match or score_match(req, resume)
    details = {k: v for k, v in m.items()
               if k not in {"score", "skill_score", "exp_score", "loc_score", "matched", "missing"}}
    prior = conn.execute(
        "SELECT match_details FROM matches WHERE requirement_id=? AND resume_id=?",
        (req["id"], resume["id"]),
    ).fetchone()
    if prior:
        try: old_details = json.loads(prior["match_details"] or "{}")
        except Exception: old_details = {}
        if isinstance(old_details, dict):
            details = {**old_details, **details}
    semantic = None
    try:
        semantic = _semantic_judge(req, resume)
        details["semantic_ai"] = semantic
        details["final_feedback"] = semantic.get("summary", "")
        details["ai_status"] = "completed"
    except Exception as exc:
        details["ai_status"] = "fallback"
        details["ai_error"] = str(exc)[:500]
    conn.execute(
        """INSERT INTO matches (requirement_id, resume_id, score, skill_score, exp_score, loc_score,
             matched_skills, missing_skills, match_details)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT (requirement_id, resume_id) DO UPDATE SET
             score=excluded.score, skill_score=excluded.skill_score, exp_score=excluded.exp_score,
             loc_score=excluded.loc_score, matched_skills=excluded.matched_skills,
             missing_skills=excluded.missing_skills, match_details=excluded.match_details""",
        (req["id"], resume["id"], m["score"], m["skill_score"], m["exp_score"], m["loc_score"],
         json.dumps(m["matched"]), json.dumps(m["missing"]), json.dumps(details, ensure_ascii=False)),
    )
    return {"rule_score": m["score"], "semantic_score": semantic.get("semantic_score") if semantic else None,
            "ai_status": details["ai_status"]}


def _persist_rule_match(conn, req, resume):
    m = score_match(req, resume)
    details = {k: v for k, v in m.items()
               if k not in {"score", "skill_score", "exp_score", "loc_score", "matched", "missing"}}
    conn.execute(
        """INSERT INTO matches (requirement_id, resume_id, score, skill_score, exp_score, loc_score,
             matched_skills, missing_skills, match_details)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT (requirement_id, resume_id) DO UPDATE SET
             score=excluded.score, skill_score=excluded.skill_score, exp_score=excluded.exp_score,
             loc_score=excluded.loc_score, matched_skills=excluded.matched_skills,
             missing_skills=excluded.missing_skills, match_details=excluded.match_details""",
        (req["id"], resume["id"], m["score"], m["skill_score"], m["exp_score"], m["loc_score"],
         json.dumps(m["matched"]), json.dumps(m["missing"]), json.dumps(details, ensure_ascii=False)),
    )
    return m


# ---------- scoring ----------
def has_skill(skill: str, text_lower: str) -> bool:
    """Legacy exact-token helper retained for the skills analytics endpoint."""
    return re.search(r"(?<!\w)" + re.escape(skill) + r"(?!\w)", text_lower) is not None


def score_match(req: sqlite3.Row, resume: sqlite3.Row) -> dict:
    """Compatibility wrapper used by the matching API."""
    return score_advanced_match(req, resume)


# ---------- accounts ----------
def _session(user_id: int) -> dict:
    return {"token": authlib.make_token(SECRET, user_id), "user": _user_by_id(user_id)}


@app.post("/api/auth/login")
def login(body: LoginIn):
    email = body.email.strip().lower()
    now = time.time()
    if limiter.blocked(email, now):
        raise HTTPException(429, "Too many failed attempts. Please wait a few minutes and try again.")
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    ok = authlib.verify_password(body.password, row["password_hash"] if row else authlib.DUMMY_HASH)
    if not row or not ok:
        limiter.fail(email, now)
        raise HTTPException(401, "Wrong email or password")
    if not row["active"]:
        raise HTTPException(403, "This account is disabled. Please contact an administrator.")
    if body.role and body.role != row["role"]:
        raise HTTPException(403, f"This is a {row['role']} account. Please use the {row['role']} sign-in.")
    limiter.reset(email)
    with db(False) as conn:
        conn.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?", (row["id"],))
    session = _session(row["id"])
    audit(session["user"], "login")
    return session


@app.post("/api/auth/register")
def register_candidate(body: RegisterIn):
    """Self-service sign-up. Always creates a candidate account; other roles are created by an admin."""
    email, name = body.email.strip().lower(), body.name.strip()
    problem = (not name and "Enter your name.") or authlib.email_problem(email) or authlib.password_problem(body.password)
    if problem:
        raise HTTPException(400, problem)
    try:
        with db() as conn:
            cur = conn.execute(
                "INSERT INTO users (email, name, password_hash, role) VALUES (?, ?, ?, 'candidate')",
                (email, name, authlib.hash_password(body.password)),
            )
            new_id = cur.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409, "An account with this email already exists.")
    return _session(new_id)


@app.get("/api/auth/me")
def me(request: Request):
    return request.state.user


@app.post("/api/auth/change-password")
def change_password(body: PasswordChange, request: Request):
    user = request.state.user
    if not user or user["id"] == 0:
        raise HTTPException(400, "Not available while authentication is off.")
    problem = authlib.password_problem(body.new_password)
    if problem:
        raise HTTPException(400, problem)
    with db() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],)).fetchone()
        if not authlib.verify_password(body.old_password, row["password_hash"]):
            raise HTTPException(400, "The current password is wrong.")
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (authlib.hash_password(body.new_password), user["id"]))
    return {"changed": True}


# ---------- admin: users and vendors ----------
ADMIN_USER_SQL = (
    "SELECT u.id, u.name, u.email, u.role, u.vendor_id, v.name AS vendor_name, u.active, "
    "u.created_at, u.last_login FROM users u LEFT JOIN vendors v ON v.id = u.vendor_id"
)


@app.get("/api/admin/users")
def admin_list_users():
    with db() as conn:
        rows = conn.execute(ADMIN_USER_SQL + " ORDER BY u.role, u.name COLLATE NOCASE").fetchall()
    return [dict(r) for r in rows]


@app.get("/api/admin/vendors")
def admin_list_vendors():
    with db() as conn:
        rows = conn.execute(
            "SELECT v.id, v.name, v.contact_email, v.active, v.created_at, "
            "(SELECT COUNT(*) FROM users u WHERE u.vendor_id = v.id) AS users "
            "FROM vendors v ORDER BY v.name COLLATE NOCASE"
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/admin/vendors")
def admin_create_vendor(body: VendorCreate):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Enter the vendor name.")
    try:
        with db() as conn:
            cur = conn.execute("INSERT INTO vendors (name, contact_email) VALUES (?, ?)", (name, body.contact_email.strip()))
            return {"id": cur.lastrowid, "name": name}
    except sqlite3.IntegrityError:
        raise HTTPException(409, "A vendor with this name already exists.")


def _active_admins(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin' AND active = 1").fetchone()[0]


@app.post("/api/admin/users")
def admin_create_user(body: UserCreate):
    email, name = body.email.strip().lower(), body.name.strip()
    problem = (
        (not name and "Enter the name.")
        or authlib.email_problem(email)
        or authlib.password_problem(body.password)
        or (body.role not in authlib.ROLES and "Choose a valid role.")
        or (body.role == "vendor" and not body.vendor_id and "Choose the vendor company for a vendor user.")
    )
    if problem:
        raise HTTPException(400, problem)
    vendor_id = body.vendor_id if body.role == "vendor" else None
    try:
        with db() as conn:
            if vendor_id and not conn.execute("SELECT 1 FROM vendors WHERE id = ?", (vendor_id,)).fetchone():
                raise HTTPException(400, "That vendor does not exist.")
            cur = conn.execute(
                "INSERT INTO users (email, name, password_hash, role, vendor_id) VALUES (?, ?, ?, ?, ?)",
                (email, name, authlib.hash_password(body.password), body.role, vendor_id),
            )
            return {"id": cur.lastrowid}
    except sqlite3.IntegrityError:
        raise HTTPException(409, "An account with this email already exists.")


@app.patch("/api/admin/users/{user_id}")
def admin_update_user(user_id: int, body: UserPatch, request: Request):
    me_id = request.state.user["id"] if request.state.user else None
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, "User not found")
        role = body.role if body.role is not None else row["role"]
        active = int(body.active) if body.active is not None else row["active"]
        vendor_id = body.vendor_id if body.vendor_id is not None else row["vendor_id"]
        if role not in authlib.ROLES:
            raise HTTPException(400, "Choose a valid role.")
        if user_id == me_id and (role != row["role"] or not active):
            raise HTTPException(400, "You cannot change your own role or disable your own account.")
        if role == "vendor" and not vendor_id:
            raise HTTPException(400, "Choose the vendor company for a vendor user.")
        if role != "vendor":
            vendor_id = None
        new_hash = row["password_hash"]
        if body.password:
            problem = authlib.password_problem(body.password)
            if problem:
                raise HTTPException(400, problem)
            new_hash = authlib.hash_password(body.password)
        name = body.name.strip() if body.name and body.name.strip() else row["name"]
        conn.execute(
            "UPDATE users SET name = ?, role = ?, active = ?, vendor_id = ?, password_hash = ? WHERE id = ?",
            (name, role, active, vendor_id, new_hash, user_id),
        )
        if _active_admins(conn) < 1:
            conn.rollback()
            raise HTTPException(400, "At least one active admin is required.")
    return {"updated": user_id}


# ---------- general ----------
@app.get("/api/ai/status")
def ai_status():
    status = semantic_ai_status() if semantic_ai_status else {
        "configured": False, "provider": provider_mode(), "note": "Semantic AI module unavailable."
    }
    return {**status, "jd_analysis_provider": provider_mode(), "jd_analysis_model": ollama_model(),
            "automatic_pair_limit": AI_MAX_PAIRS_PER_UPLOAD, "minimum_rule_score_for_ai": AI_MIN_RULE_SCORE}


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
@app.get("/api/backup/profiles-requirements")
def backup_profiles_requirements():
    """Download a workbook backup of all candidate profiles and requirements."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    with db() as conn:
        profile_rows = conn.execute("SELECT * FROM resumes ORDER BY id").fetchall()
        requirement_rows = conn.execute("SELECT * FROM requirements ORDER BY id").fetchall()

    workbook = Workbook()
    profiles_sheet = workbook.active
    profiles_sheet.title = "Candidate Profiles"
    requirements_sheet = workbook.create_sheet("Requirements")

    def write_sheet(sheet, rows):
        headers = list(rows[0].keys()) if rows else []
        if not headers:
            # Keep an informative empty sheet even when the table has no records.
            headers = ["No records"]
            sheet.append(headers)
            sheet.append(["No data available at backup time"])
            return
        sheet.append(headers)
        for row in rows:
            sheet.append([row[key] for key in headers])
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="C51E29")
            cell.alignment = Alignment(vertical="center")
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for column_cells in sheet.columns:
            max_len = min(max(len(str(cell.value or "")) for cell in column_cells) + 2, 55)
            sheet.column_dimensions[column_cells[0].column_letter].width = max(12, max_len)

    write_sheet(profiles_sheet, profile_rows)
    write_sheet(requirements_sheet, requirement_rows)

    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    filename = f"TalentFlow_Profiles_Requirements_Backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/requirements/parse-document")
async def parse_requirement_document(file: UploadFile = File(...)):
    """Extract a draft requirement from one customer PDF, DOCX or legacy DOC; does not write to DB."""
    filename = Path(file.filename or "upload").name
    suffix = Path(filename).suffix.lower()
    if suffix not in {".pdf", ".docx", ".doc"}:
        raise HTTPException(400, "Please upload an individual PDF, DOCX or legacy DOC SOW/JD document")
    content = await file.read()
    if not content:
        raise HTTPException(400, "The uploaded document is empty")
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(413, "Document is larger than the 15 MB limit")
    try:
        result = parse_sow_document(filename, content)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    # Preserve original extracted text for AI analysis; keep it out of the API model.
    raw_jd_text = result.pop("_raw_text", "")

    # Keep deterministic skills so the draft remains useful if Ollama times out.
    parser_skill_hints = result.get("skills", "")
    result["source_document"] = filename

    draft = Requirement(**{
        k: v for k, v in result.items()
        if k in Requirement.model_fields
    })
    ai_result = _apply_jd_ai_analysis(
        draft,
        raw_text=raw_jd_text or _requirement_jd_text(draft)
    )

    result.update({
        "skills": draft.skills,
        "desirable_skills": draft.desirable_skills,
        "experience_years": draft.experience_years,
        "education": draft.education,
        "analysis_json": draft.analysis_json,
        "ai_analysis": ai_result,
        "unclassified_skill_hints": parser_skill_hints,
    })
    return result


@app.get("/api/requirements")
def list_requirements():
    with db() as conn:
        rows = conn.execute(
            f"SELECT {REQ_COLUMNS} FROM requirements ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/requirements")
def create_requirement(req: Requirement):
    ai_result = _apply_jd_ai_analysis(req)
    with db() as conn:
        conn.execute(INSERT_REQ, req_tuple(req))
    return {**req.model_dump(), "ai_analysis": ai_result}


def _find_requirement_duplicate(conn, req_id: str, customer: str, source_document: str, document_hash: str):
    """Find exact-content duplicates first, then same customer/SOW number, then filename."""
    if document_hash:
        row = conn.execute(
            "SELECT id, req_id, customer, title, source_document, revision_number FROM requirements WHERE document_hash = ? LIMIT 1",
            (document_hash,),
        ).fetchone()
        if row:
            return "exact_content", dict(row)
    if req_id.strip():
        row = conn.execute(
            "SELECT id, req_id, customer, title, source_document, revision_number FROM requirements "
            "WHERE LOWER(TRIM(COALESCE(req_id,''))) = LOWER(TRIM(?)) "
            "AND LOWER(TRIM(COALESCE(customer,''))) = LOWER(TRIM(?)) ORDER BY id DESC LIMIT 1",
            (req_id, customer),
        ).fetchone()
        if row:
            return "same_sow_number", dict(row)
    if source_document.strip():
        row = conn.execute(
            "SELECT id, req_id, customer, title, source_document, revision_number FROM requirements "
            "WHERE LOWER(TRIM(COALESCE(source_document,''))) = LOWER(TRIM(?)) ORDER BY id DESC LIMIT 1",
            (source_document,),
        ).fetchone()
        if row:
            return "same_filename", dict(row)
    return None, None


@app.post("/api/requirements/check-duplicate")
def check_requirement_duplicate(body: RequirementDuplicateCheck):
    with db() as conn:
        match_type, existing = _find_requirement_duplicate(
            conn, body.req_id, body.customer, body.source_document, body.document_hash
        )
    return {"duplicate": bool(existing), "match_type": match_type, "existing": existing}


@app.post("/api/requirements/save-reviewed")
def save_reviewed_requirement(body: ReviewedRequirementSave, request: Request):
    req = body.requirement
    ai_result = _apply_jd_ai_analysis(req)
    decision = (body.decision or "create").lower()
    if decision not in {"create", "skip", "update", "revision"}:
        raise HTTPException(400, "Invalid duplicate handling decision")
    with db() as conn:
        match_type, existing = _find_requirement_duplicate(
            conn, req.req_id, req.customer, req.source_document, req.document_hash
        )
        if decision == "skip":
            return {"action": "skipped", "existing_id": existing["id"] if existing else None, "match_type": match_type or "batch_duplicate"}
        if existing and decision == "create":
            raise HTTPException(409, {"message": "A matching SOW/JD already exists. Choose skip, update, or revision.", "existing": existing, "match_type": match_type})
        if decision == "update":
            target_id = body.existing_id or (existing["id"] if existing else None)
            if not target_id:
                raise HTTPException(404, "No existing requirement was found to update")
            values = req_tuple(req)
            conn.execute(
                "UPDATE requirements SET customer=?, title=?, skills=?, experience_years=?, location=?, openings=?, "
                "req_id=?, max_experience_years=?, desirable_skills=?, priority=?, status=?, education=?, notice_period=?, "
                "posted_date=?, hiring_manager=?, description=?, source_document=?, project_domain=?, duration_months=?, "
                "grade=?, deliverables=?, responsibilities=?, acceptance_criteria=?, education_experience_requirements=?, "
                "document_hash=?, revision_of=?, revision_number=?, analysis_json=? WHERE id=?",
                values + (target_id,),
            )
            result = {"action": "updated", "id": target_id}
        else:
            target_id = None
            if decision == "revision":
                target_id = body.existing_id or (existing["id"] if existing else None)
                if not target_id:
                    raise HTTPException(404, "No existing SOW/JD was found to link this revision")
                latest = conn.execute("SELECT COALESCE(MAX(revision_number),1) AS n FROM requirements WHERE id=? OR revision_of=?", (target_id, target_id)).fetchone()
                req.revision_of = target_id
                req.revision_number = int(latest["n"] or 1) + 1
            conn.execute(INSERT_REQ, req_tuple(req))
            new_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            if decision == "revision":
                # the older revisions are no longer open: vendors stop seeing them and coverage ignores them
                old = conn.execute("SELECT revision_of FROM requirements WHERE id=?", (target_id,)).fetchone()
                root = old["revision_of"] if old and old["revision_of"] else target_id
                conn.execute(
                    "UPDATE requirements SET status='Superseded' WHERE id != ? AND (id IN (?, ?) OR revision_of IN (?, ?))",
                    (new_id, target_id, root, target_id, root),
                )
            result = {"action": "created" if decision != "revision" else "revision_saved", "id": new_id, "revision_of": req.revision_of, "revision_number": req.revision_number}
    audit(request.state.user, "requirement." + result["action"], f"requirement {result['id']} {req.req_id or req.title}".strip())
    result["ai_analysis"] = ai_result
    return result


@app.post("/api/requirements/bulk-delete")
def bulk_delete_requirements(body: dict, request: Request):
    user = request.state.user or {}
    ids = body.get("ids") or []
    delete_all = bool(body.get("delete_all", False))
    if delete_all and user.get("role") != "admin":
        raise HTTPException(403, "Only an administrator can delete all requirements. Select the ones to delete instead.")
    if not delete_all:
        if not isinstance(ids, list) or not ids:
            raise HTTPException(400, "Select at least one requirement to delete")
        try:
            ids = sorted({int(value) for value in ids})
        except (TypeError, ValueError):
            raise HTTPException(400, "Requirement IDs must be integers")
    with db() as conn:
        if delete_all:
            deleted_ids = [row["id"] for row in conn.execute("SELECT id FROM requirements").fetchall()]
            vendor_subs = conn.execute("SELECT COUNT(*) FROM matches WHERE vendor_id IS NOT NULL").fetchone()[0]
            conn.execute("DELETE FROM requirements")
        else:
            placeholders = ",".join("?" for _ in ids)
            deleted_ids = [row["id"] for row in conn.execute(f"SELECT id FROM requirements WHERE id IN ({placeholders})", ids).fetchall()]
            vendor_subs = 0
            if deleted_ids:
                actual = ",".join("?" for _ in deleted_ids)
                vendor_subs = conn.execute(f"SELECT COUNT(*) FROM matches WHERE vendor_id IS NOT NULL AND requirement_id IN ({actual})", deleted_ids).fetchone()[0]
                conn.execute(f"DELETE FROM matches WHERE requirement_id IN ({actual})", deleted_ids)
                conn.execute(f"DELETE FROM requirements WHERE id IN ({actual})", deleted_ids)
    audit(user, "requirement.bulk_delete", f"{len(deleted_ids)} deleted{' (all)' if delete_all else ''}, {vendor_subs} vendor submission(s) removed; ids {deleted_ids[:30]}")
    return {"deleted": len(deleted_ids), "ids": deleted_ids, "vendor_submissions_removed": vendor_subs}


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
            "must_have_pass": m.get("must_have_pass", True),
            "strong": is_strong(m),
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
            (r[0].strip().lower(), (r[1] or "").strip().lower())
            for r in conn.execute("SELECT req_id, customer FROM requirements WHERE req_id != ''")
        }

    valid, errors, seen = [], [], set()
    for i, raw in enumerate(rows, start=2):  # row 1 is the header
        try:
            req = parse_requirement_row(raw)
            if req is None:  # blank row
                continue
            if req.req_id:
                key = (req.req_id.strip().lower(), req.customer.strip().lower())
                if key in existing or key in seen:
                    raise ValueError(f"{req.req_id} already exists for this customer - skipped")
                seen.add(key)
            _apply_jd_ai_analysis(req)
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
            "SELECT r.id, r.filename, r.name, r.email, r.phone, r.experience_years, r.uploaded_at, "
            "r.owner_vendor_id, v.name AS vendor "
            "FROM resumes r LEFT JOIN vendors v ON v.id = r.owner_vendor_id ORDER BY r.id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/resumes/bulk-delete")
def bulk_delete_resumes(body: dict, request: Request):
    user = request.state.user or {}
    ids = body.get("ids") or []
    delete_all = bool(body.get("delete_all", False))
    if delete_all and user.get("role") != "admin":
        raise HTTPException(403, "Only an administrator can delete all candidate profiles. Select the ones to delete instead.")
    if not delete_all:
        if not isinstance(ids, list) or not ids:
            raise HTTPException(400, "Select at least one candidate profile to delete")
        try:
            ids = sorted({int(value) for value in ids})
        except (TypeError, ValueError):
            raise HTTPException(400, "Resume IDs must be integers")
    with db() as conn:
        if delete_all:
            deleted_ids = [row["id"] for row in conn.execute("SELECT id FROM resumes").fetchall()]
            vendor_subs = conn.execute("SELECT COUNT(*) FROM matches WHERE vendor_id IS NOT NULL").fetchone()[0]
            conn.execute("DELETE FROM resumes")
        else:
            placeholders = ",".join("?" for _ in ids)
            deleted_ids = [row["id"] for row in conn.execute(f"SELECT id FROM resumes WHERE id IN ({placeholders})", ids).fetchall()]
            vendor_subs = 0
            if deleted_ids:
                actual = ",".join("?" for _ in deleted_ids)
                vendor_subs = conn.execute(f"SELECT COUNT(*) FROM matches WHERE vendor_id IS NOT NULL AND resume_id IN ({actual})", deleted_ids).fetchone()[0]
                conn.execute(f"DELETE FROM matches WHERE resume_id IN ({actual})", deleted_ids)
                conn.execute(f"DELETE FROM resumes WHERE id IN ({actual})", deleted_ids)
    audit(user, "resume.bulk_delete", f"{len(deleted_ids)} deleted{' (all)' if delete_all else ''}, {vendor_subs} vendor submission(s) removed; ids {deleted_ids[:30]}")
    return {"deleted": len(deleted_ids), "ids": deleted_ids, "vendor_submissions_removed": vendor_subs}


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


def _find_resume_duplicate(conn, file_hash: str, email: str, phone: str):
    """Same rules for every upload: exact file, then email, then phone. Returns (row, reason) or (None, "")."""
    row = conn.execute(
        "SELECT id, name, filename, owner_vendor_id FROM resumes WHERE resume_hash = ? AND resume_hash <> '' LIMIT 1",
        (file_hash,),
    ).fetchone()
    if row:
        return row, "same resume file content"
    if email:
        row = conn.execute(
            "SELECT id, name, filename, owner_vendor_id FROM resumes WHERE lower(trim(email)) = ? LIMIT 1", (email,)
        ).fetchone()
        if row:
            return row, "same email address"
    if len(phone) >= 8:
        # compare digits only, and only the last 10, so spacing, dashes and a +91 / 0 prefix cannot hide a duplicate
        for existing in conn.execute("SELECT id, name, filename, phone, owner_vendor_id FROM resumes WHERE phone <> ''").fetchall():
            existing_phone = re.sub(r"\D", "", existing["phone"] or "")
            if len(existing_phone) >= 8 and existing_phone[-10:] == phone[-10:]:
                return existing, "same phone number"
    return None, ""


@app.post("/api/resumes/upload")
async def upload_resumes(request: Request, files: list[UploadFile] = File(...)):
    """Upload readable resumes while preventing duplicate candidate records.

    Duplicate priority:
    1. Exact uploaded file content (SHA-256).
    2. Normalized email address.
    3. Normalized phone number (at least 8 digits).
    """
    added, errors, skipped, new_resume_ids = 0, [], [], []
    with db() as conn:
        for f in files:
            filename = f.filename or "resume"
            try:
                raw = await f.read()
                if not raw:
                    raise ValueError("empty file")
                file_hash = hashlib.sha256(raw).hexdigest()
                text = extract_text(filename, raw)
                if not text.strip():
                    raise ValueError("no readable text (scanned PDF?)")
                p = parse_resume(filename, text)

                email = (p.get("email") or "").strip().lower()
                phone = re.sub(r"\D", "", p.get("phone") or "")
                duplicate, reason = _find_resume_duplicate(conn, file_hash, email, phone)

                if duplicate:
                    skipped.append({
                        "filename": filename,
                        "existing_id": duplicate["id"],
                        "existing_name": duplicate["name"] or duplicate["filename"],
                        "reason": reason,
                    })
                    continue

                conn.execute(
                    """INSERT INTO resumes
                       (filename, name, email, phone, experience_years, text, resume_hash)
                       VALUES (:filename, :name, :email, :phone, :experience_years, :text, :resume_hash)""",
                    {**p, "resume_hash": file_hash},
                )
                new_resume_ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
                added += 1
            except Exception as e:
                errors.append(f"{filename}: {e}")
    ai_evaluated = ai_completed = 0
    if new_resume_ids:
        with db() as conn:
            reqs = conn.execute(
                "SELECT * FROM requirements WHERE LOWER(TRIM(COALESCE(status,''))) IN ('','open','urgent')"
            ).fetchall()
            new_rows = []
            for rid in new_resume_ids:
                row = conn.execute("SELECT * FROM resumes WHERE id=?", (rid,)).fetchone()
                if row:
                    new_rows.append(row)
            pair_candidates = []
            for req in reqs:
                for resume in new_rows:
                    m = _persist_rule_match(conn, req, resume)
                    if float(m.get("score", 0)) >= AI_MIN_RULE_SCORE:
                        pair_candidates.append((req, resume, m))
            pair_candidates.sort(key=lambda x: float(x[2].get("score", 0)), reverse=True)
            for req, resume, m in pair_candidates[:AI_MAX_PAIRS_PER_UPLOAD]:
                result = _evaluate_and_store_pair(conn, req, resume, m)
                ai_evaluated += 1
                ai_completed += result["ai_status"] == "completed"
    if added or skipped:
        audit(request.state.user, "resume.upload", f"{added} added, {len(skipped)} duplicate(s) skipped; AI pairs {ai_evaluated}, completed {ai_completed}")
    return {"added": added, "skipped": skipped, "errors": errors,
            "ai_evaluated": ai_evaluated, "ai_completed": ai_completed,
            "ai_limit": AI_MAX_PAIRS_PER_UPLOAD}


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
            "must_have_pass": m.get("must_have_pass", True),
            "strong": is_strong(m),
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


# ---------- interview guide ----------
@app.get("/api/interview/questions")
def interview_questions(
    requirement_id: int, resume_id: int | None = None, level: str = "auto", max_skills: int = 10
):
    """Interview / screening questions with model answers for one requirement.
    Give resume_id to tailor the guide to a candidate (gaps to probe, skills to verify)."""
    with db() as conn:
        req = conn.execute("SELECT * FROM requirements WHERE id = ?", (requirement_id,)).fetchone()
        if not req:
            raise HTTPException(404, "Requirement not found")
        resume = None
        if resume_id is not None:
            resume = conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()
            if not resume:
                raise HTTPException(404, "Resume not found")

    skills = [s.strip() for s in (req["skills"] or "").split(",") if s.strip()]
    candidate = None
    if resume:
        m = score_match(req, resume)
        matched = {x.lower() for x in m["matched"]}
        candidate = {
            "id": resume["id"],
            "name": resume["name"] or resume["filename"],
            "email": resume["email"],
            "experience_years": resume["experience_years"],
            "score": m["score"],
            "matched": [s for s in skills if s.lower() in matched],
            "missing": [s for s in skills if s.lower() not in matched],
        }

    guide = build_interview(
        {
            "title": req["title"],
            "customer": req["customer"],
            "location": req["location"],
            "experience_years": req["experience_years"],
            "skills": req["skills"],
            "desirable_skills": req["desirable_skills"],
            "description": req["description"],
        },
        candidate,
        level,
        max(1, min(max_skills, 25)),
    )
    guide["requirement"] = {
        "id": req["id"], "req_id": req["req_id"], "customer": (req["customer"] or "").strip(),
        "title": req["title"], "location": req["location"],
        "experience_years": req["experience_years"], "max_experience_years": req["max_experience_years"],
    }
    guide["candidate"] = candidate
    return guide


# ---------- overall summary ----------
STRONG_SCORE, PARTIAL_SCORE = 65, 40


def is_strong(m: dict) -> bool:
    """Strong match = every mandatory skill was found AND the score reaches STRONG_SCORE."""
    return bool(m.get("must_have_pass", True)) and m["score"] >= STRONG_SCORE


def _stored_strong(row) -> bool:
    """Same rule for a saved match row (the mandatory-skill result is kept in match_details)."""
    try:
        gate = json.loads(row["match_details"] or "{}").get("must_have_pass", True)
    except ValueError:
        gate = True
    return bool(gate) and row["score"] >= STRONG_SCORE


_SUMMARY_CACHE: dict = {"version": -1, "data": None}


@app.get("/api/summary")
def overall_summary(refresh: int = 0):
    """The overall picture. The result is reused until a requirement, resume or match changes."""
    version = _DATA_VERSION[0]
    if not refresh and _SUMMARY_CACHE["data"] is not None and _SUMMARY_CACHE["version"] == version:
        return {**_SUMMARY_CACHE["data"], "cached": True}
    data = _compute_summary()
    if _DATA_VERSION[0] == version:  # nothing changed while we were calculating
        _SUMMARY_CACHE.update(version=version, data=data)
    return {**data, "cached": False}


def _compute_summary():
    """Every resume scored against every requirement (nothing is saved). Superseded revisions are left out."""
    with db() as conn:
        reqs = conn.execute(
            "SELECT * FROM requirements WHERE LOWER(COALESCE(status, '')) != 'superseded' ORDER BY id"
        ).fetchall()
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
            m = score_match(q, r)
            sc = m["score"]
            rb = resume_best[r["id"]]
            if is_strong(m):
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
        "thresholds": {"strong": STRONG_SCORE, "partial": PARTIAL_SCORE, "needs_all_mandatory": True},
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
        # Always refresh deterministic scores first; semantic review is then applied to
        # the highest-scoring plausible candidates to keep local Ollama runtime bounded.
        scored = [(r, score_match(req, r)) for r in resumes]
        for r, m in scored:
            _persist_rule_match(conn, req, r)
        ai_candidates = [(r, m) for r, m in scored if float(m.get("score", 0)) >= AI_MIN_RULE_SCORE]
        ai_candidates.sort(key=lambda item: float(item[1].get("score", 0)), reverse=True)
        ai_done = 0
        ai_errors = 0
        for r, m in ai_candidates[:AI_MAX_PAIRS_PER_UPLOAD]:
            result = _evaluate_and_store_pair(conn, req, r, m)
            ai_done += result["ai_status"] == "completed"
            ai_errors += result["ai_status"] != "completed"
    return {"matched": len(resumes), "ai_evaluated": min(len(ai_candidates), AI_MAX_PAIRS_PER_UPLOAD),
            "ai_completed": ai_done, "ai_fallback": ai_errors,
            "ai_limit": AI_MAX_PAIRS_PER_UPLOAD}


@app.post("/api/matches/ai-review/{requirement_id}/{resume_id}")
def ai_review_match(requirement_id: int, resume_id: int):
    with db() as conn:
        req = conn.execute("SELECT * FROM requirements WHERE id=?", (requirement_id,)).fetchone()
        resume = conn.execute("SELECT * FROM resumes WHERE id=?", (resume_id,)).fetchone()
        if not req or not resume:
            raise HTTPException(404, "Requirement or resume not found")
        result = _evaluate_and_store_pair(conn, req, resume)
    return result


@app.get("/api/matches")
def list_matches(requirement_id: int):
    with db() as conn:
        rows = conn.execute(
            """
            SELECT m.id, m.requirement_id, m.resume_id, m.score, m.skill_score, m.exp_score,
                   m.loc_score, m.matched_skills, m.missing_skills, m.match_details, m.status, m.notes,
                   m.source, m.vendor_id, v.name AS vendor_name, m.feedback, m.updated_at,
                   (SELECT COUNT(*) FROM comments c WHERE c.match_id = m.id) AS comment_count,
                   r.name AS candidate, r.email, r.phone, r.experience_years AS resume_experience
            FROM matches m JOIN resumes r ON r.id = m.resume_id
            LEFT JOIN vendors v ON v.id = m.vendor_id
            WHERE m.requirement_id = ?
            ORDER BY m.score DESC
            """,
            (requirement_id,),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["matched_skills"] = json.loads(d["matched_skills"] or "[]")
        d["missing_skills"] = json.loads(d["missing_skills"] or "[]")
        d["match_details"] = json.loads(d.get("match_details") or "{}")
        out.append(d)
    return out


@app.patch("/api/matches/{match_id}")
def update_match(match_id: int, body: MatchUpdate, request: Request):
    if body.status and body.status not in STATUSES:
        raise HTTPException(400, "Invalid status")
    changed = ""
    with db() as conn:
        old = conn.execute("SELECT status FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not old:
            raise HTTPException(404, "Profile not found")
        if body.status is not None:
            conn.execute("UPDATE matches SET status = ? WHERE id = ?", (body.status, match_id))
            if body.status != old["status"]:
                changed = f"match {match_id}: {old['status']} -> {body.status}"
        if body.notes is not None:
            conn.execute("UPDATE matches SET notes = ? WHERE id = ?", (body.notes, match_id))
        if body.feedback is not None:
            conn.execute("UPDATE matches SET feedback = ? WHERE id = ?", (body.feedback.strip()[:1000], match_id))
        conn.execute("UPDATE matches SET updated_at = ? WHERE id = ?", (_now(), match_id))
    if changed:
        audit(request.state.user, "status.change", changed)
    return {"updated": match_id}


# ---------- profile review (recruiters and admins) ----------
SUBMISSION_SQL = """
    SELECT m.id, m.requirement_id, m.resume_id, m.score, m.skill_score, m.exp_score, m.loc_score,
           m.matched_skills, m.missing_skills, m.status, m.notes, m.feedback, m.source, m.vendor_id,
           v.name AS vendor_name, m.submitted_at, m.updated_at,
           q.req_id, q.title, q.customer, q.location AS req_location,
           r.name AS candidate, r.filename, r.email, r.experience_years AS resume_experience,
           (SELECT COUNT(*) FROM comments c WHERE c.match_id = m.id) AS comment_count
    FROM matches m
    JOIN requirements q ON q.id = m.requirement_id
    JOIN resumes r ON r.id = m.resume_id
    LEFT JOIN vendors v ON v.id = m.vendor_id
"""


def _submission_row(row) -> dict:
    d = dict(row)
    d["matched_skills"] = json.loads(d["matched_skills"] or "[]")
    d["missing_skills"] = json.loads(d["missing_skills"] or "[]")
    return d


@app.get("/api/submissions")
def list_submissions(
    requirement_id: int | None = None, vendor_id: int | None = None, status: str | None = None, scope: str = "inbox"
):
    """The review inbox: vendor submissions plus any profile that was reviewed or commented on.
    Use scope=all to list every requirement-profile pair."""
    where, args = [], []
    if scope != "all":
        where.append("(m.source != 'recruiter' OR m.status != 'pending' OR EXISTS "
                     "(SELECT 1 FROM comments c WHERE c.match_id = m.id))")
    if requirement_id is not None:
        where.append("m.requirement_id = ?"); args.append(requirement_id)
    if vendor_id is not None:
        where.append("m.vendor_id = ?"); args.append(vendor_id)
    if status:
        where.append("m.status = ?"); args.append(status)
    sql = SUBMISSION_SQL + (" WHERE " + " AND ".join(where) if where else "")
    sql += " ORDER BY COALESCE(m.updated_at, m.submitted_at) DESC, m.id DESC LIMIT 500"
    with db() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [_submission_row(r) for r in rows]


def _ensure_match(conn, req, resume, source="recruiter", vendor_id=None, user_id=None):
    """Returns the match row id for this requirement and profile, creating (and scoring) it when missing."""
    row = conn.execute("SELECT id FROM matches WHERE requirement_id = ? AND resume_id = ?", (req["id"], resume["id"])).fetchone()
    if row:
        return row["id"], False
    m = score_match(req, resume)
    now = _now()
    details = {k: v for k, v in m.items() if k not in {"score", "skill_score", "exp_score", "loc_score", "matched", "missing"}}
    cur = conn.execute(
        "INSERT INTO matches (requirement_id, resume_id, score, skill_score, exp_score, loc_score, matched_skills, "
        "missing_skills, match_details, source, vendor_id, submitted_by, submitted_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (req["id"], resume["id"], m["score"], m["skill_score"], m["exp_score"], m["loc_score"],
         json.dumps(m["matched"]), json.dumps(m["missing"]), json.dumps(details), source, vendor_id, user_id,
         now if source != "recruiter" else None, now),
    )
    return cur.lastrowid, True


@app.post("/api/submissions")
def open_for_review(body: ReviewCreate, request: Request):
    """Adds any profile to the review inbox for a requirement, so it can be commented on and tracked."""
    with db() as conn:
        req = conn.execute("SELECT * FROM requirements WHERE id = ?", (body.requirement_id,)).fetchone()
        resume = conn.execute("SELECT * FROM resumes WHERE id = ?", (body.resume_id,)).fetchone()
        if not req or not resume:
            raise HTTPException(404, "Requirement or profile not found")
        match_id, created = _ensure_match(conn, req, resume, "recruiter", None, (request.state.user or {}).get("id"))
    if created:
        audit(request.state.user, "review.open", f"match {match_id}")
    return {"id": match_id, "created": created}


@app.get("/api/matches/{match_id}/comments")
def list_comments(match_id: int):
    with db() as conn:
        rows = conn.execute(
            "SELECT id, author_name, author_role, body, visibility, created_at FROM comments "
            "WHERE match_id = ? ORDER BY id", (match_id,)
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/matches/{match_id}/comments")
def add_comment(match_id: int, body: CommentIn, request: Request):
    text = body.body.strip()
    if not text:
        raise HTTPException(400, "Write a comment first.")
    if len(text) > 2000:
        raise HTTPException(400, "Comments can be up to 2000 characters.")
    if body.visibility not in ("internal", "vendor"):
        raise HTTPException(400, "Visibility must be internal or vendor.")
    user = request.state.user or {}
    with db() as conn:
        m = conn.execute("SELECT id, vendor_id FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not m:
            raise HTTPException(404, "Profile not found")
        if body.visibility == "vendor" and not m["vendor_id"]:
            raise HTTPException(400, "This profile was not submitted by a vendor, so there is nobody to share it with.")
        cur = conn.execute(
            "INSERT INTO comments (match_id, author_id, author_name, author_role, body, visibility) VALUES (?,?,?,?,?,?)",
            (match_id, user.get("id"), user.get("name", ""), user.get("role", ""), text, body.visibility),
        )
        conn.execute("UPDATE matches SET updated_at = ? WHERE id = ?", (_now(), match_id))
        new_id = cur.lastrowid
    audit(user, "comment.add", f"match {match_id} ({body.visibility})")
    return {"id": new_id}


# ---------- vendor workspace ----------
def _vendor_ctx(request: Request) -> dict:
    u = request.state.user
    if not u or u.get("role") != "vendor" or not u.get("vendor_id"):
        raise HTTPException(403, "This page is for vendor accounts.")
    return u


def _redact_customers(text: str | None, names: list[str]) -> str:
    """Removes customer names from text that vendors can read (also the "(Customer)" suffix some titles carry)."""
    out = text or ""
    for name in sorted({n.strip() for n in names if n and n.strip()}, key=len, reverse=True):
        pattern = r"[\s\-]*".join(re.escape(part) for part in re.split(r"[\s\-]+", name))
        out = re.sub(rf"\s*[\(\[]\s*{pattern}\s*[\)\]]", "", out, flags=re.I)
        out = re.sub(rf"(?<!\w){pattern}(?!\w)", "the customer", out, flags=re.I)
    return out


VENDOR_TEXT_FIELDS = ("title", "description", "project_domain", "deliverables", "responsibilities", "education_experience_requirements")


def _requirement_open(status: str | None) -> bool:
    return (status or "").strip().lower() in OPEN_REQUIREMENT_STATUSES


@app.get("/api/portal/requirements")
def portal_requirements(request: Request):
    """Read-only list of requirements for vendors. No customer name, hiring manager or internal data."""
    user = _vendor_ctx(request)
    with db() as conn:
        rows = conn.execute(
            "SELECT id, req_id, title, skills, desirable_skills, experience_years, max_experience_years, location, "
            "openings, priority, status, education, notice_period, posted_date, description, project_domain, "
            "duration_months, grade, deliverables, responsibilities, education_experience_requirements "
            "FROM requirements WHERE LOWER(COALESCE(status, '')) != 'superseded' ORDER BY id DESC"
        ).fetchall()
        customer_names = [r[0] for r in conn.execute("SELECT DISTINCT customer FROM requirements WHERE TRIM(COALESCE(customer, '')) != ''")]
        mine = conn.execute(
            "SELECT requirement_id, resume_id FROM matches WHERE vendor_id = ? AND status != 'withdrawn'",
            (user["vendor_id"],),
        ).fetchall()
    sent: dict[int, list[int]] = {}
    for m in mine:
        sent.setdefault(m["requirement_id"], []).append(m["resume_id"])
    out = []
    for r in rows:
        d = dict(r)
        for field in VENDOR_TEXT_FIELDS:
            d[field] = _redact_customers(d.get(field), customer_names)
        d["open"] = _requirement_open(d["status"])
        d["submitted_resume_ids"] = sent.get(d["id"], [])
        out.append(d)
    return out


@app.get("/api/portal/profiles")
def portal_profiles(request: Request):
    user = _vendor_ctx(request)
    with db() as conn:
        rows = conn.execute(
            "SELECT r.id, r.filename, r.name, r.email, r.phone, r.experience_years, r.uploaded_at, "
            "(SELECT COUNT(*) FROM matches m WHERE m.resume_id = r.id AND m.vendor_id = ? AND m.status != 'withdrawn') AS submissions "
            "FROM resumes r WHERE r.owner_vendor_id = ? ORDER BY r.id DESC",
            (user["vendor_id"], user["vendor_id"]),
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/portal/profiles/{resume_id}")
def portal_profile(resume_id: int, request: Request):
    user = _vendor_ctx(request)
    with db() as conn:
        row = conn.execute(
            "SELECT id, filename, name, email, phone, experience_years, uploaded_at, text FROM resumes "
            "WHERE id = ? AND owner_vendor_id = ?", (resume_id, user["vendor_id"]),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Profile not found")
    return dict(row)


@app.post("/api/portal/profiles")
async def portal_upload_profiles(request: Request, files: list[UploadFile] = File(...)):
    user = _vendor_ctx(request)
    added, errors = 0, []
    with db() as conn:
        for f in files:
            try:
                raw = await f.read()
                if not raw:
                    raise ValueError("empty file")
                file_hash = hashlib.sha256(raw).hexdigest()
                text = extract_text(f.filename or "", raw)
                if not text.strip():
                    raise ValueError("no readable text (scanned PDF?)")
                p = parse_resume(f.filename or "resume", text)
                email = (p.get("email") or "").strip().lower()
                phone = re.sub(r"\D", "", p.get("phone") or "")
                duplicate, _reason = _find_resume_duplicate(conn, file_hash, email, phone)
                if duplicate:
                    if duplicate["owner_vendor_id"] == user["vendor_id"]:
                        raise ValueError(f"you already uploaded this profile ({duplicate['name'] or duplicate['filename']})")
                    raise ValueError("this profile is already registered in TalentFlow and cannot be added again")
                p["owner_vendor_id"], p["uploaded_by"], p["resume_hash"] = user["vendor_id"], user["id"], file_hash
                conn.execute(
                    "INSERT INTO resumes (filename, name, email, phone, experience_years, text, owner_vendor_id, uploaded_by, resume_hash) "
                    "VALUES (:filename, :name, :email, :phone, :experience_years, :text, :owner_vendor_id, :uploaded_by, :resume_hash)", p,
                )
                added += 1
            except Exception as e:
                errors.append(f"{f.filename}: {e}")
    if added:
        audit(user, "vendor.upload", f"{added} profile(s)")
    return {"added": added, "errors": errors}


@app.delete("/api/portal/profiles/{resume_id}")
def portal_delete_profile(resume_id: int, request: Request):
    user = _vendor_ctx(request)
    with db() as conn:
        if not conn.execute("SELECT 1 FROM resumes WHERE id = ? AND owner_vendor_id = ?", (resume_id, user["vendor_id"])).fetchone():
            raise HTTPException(404, "Profile not found")
        if conn.execute("SELECT 1 FROM matches WHERE resume_id = ? AND vendor_id IS NOT NULL", (resume_id,)).fetchone():
            raise HTTPException(400, "This profile was submitted to a requirement. Withdraw the submission instead of deleting it.")
        conn.execute("DELETE FROM resumes WHERE id = ?", (resume_id,))
    audit(user, "vendor.delete_profile", f"resume {resume_id}")
    return {"deleted": resume_id}


@app.post("/api/portal/submissions")
def portal_submit(body: SubmitIn, request: Request):
    """Submit one or more of the vendor's own profiles to an open requirement."""
    user = _vendor_ctx(request)
    if not body.resume_ids:
        raise HTTPException(400, "Choose at least one profile to submit.")
    added, skipped = 0, []
    with db() as conn:
        req = conn.execute("SELECT * FROM requirements WHERE id = ?", (body.requirement_id,)).fetchone()
        if not req:
            raise HTTPException(404, "Requirement not found")
        if not _requirement_open(req["status"]):
            raise HTTPException(400, f"This requirement is {req['status'] or 'closed'} and is not accepting submissions.")
        for rid in dict.fromkeys(body.resume_ids):
            resume = conn.execute("SELECT * FROM resumes WHERE id = ? AND owner_vendor_id = ?", (rid, user["vendor_id"])).fetchone()
            if not resume:
                skipped.append(f"Profile {rid}: not found in your profiles")
                continue
            row = conn.execute("SELECT id, vendor_id, status FROM matches WHERE requirement_id = ? AND resume_id = ?", (req["id"], rid)).fetchone()
            name = resume["name"] or resume["filename"]
            if row and row["vendor_id"] == user["vendor_id"] and row["status"] != "withdrawn":
                skipped.append(f"{name}: already submitted")
            elif row:  # re-submit after withdrawing, or adopt a row the recruiters created earlier
                conn.execute(
                    "UPDATE matches SET source = 'vendor', vendor_id = ?, submitted_by = ?, submitted_at = ?, updated_at = ?, "
                    "status = CASE WHEN status = 'withdrawn' THEN 'pending' ELSE status END WHERE id = ?",
                    (user["vendor_id"], user["id"], _now(), _now(), row["id"]),
                )
                added += 1
            else:
                _ensure_match(conn, req, resume, "vendor", user["vendor_id"], user["id"])
                added += 1
    if added:
        audit(user, "vendor.submit", f"{added} profile(s) to requirement {body.requirement_id}")
    return {"added": added, "skipped": skipped}


@app.post("/api/portal/submissions/{match_id}/withdraw")
def portal_withdraw(match_id: int, request: Request):
    user = _vendor_ctx(request)
    with db() as conn:
        m = conn.execute("SELECT id, status FROM matches WHERE id = ? AND vendor_id = ?", (match_id, user["vendor_id"])).fetchone()
        if not m:
            raise HTTPException(404, "Submission not found")
        if m["status"] in ("placed", "withdrawn"):
            raise HTTPException(400, f"A {m['status']} submission cannot be withdrawn.")
        conn.execute("UPDATE matches SET status = 'withdrawn', updated_at = ? WHERE id = ?", (_now(), match_id))
    audit(user, "vendor.withdraw", f"match {match_id}")
    return {"withdrawn": match_id}


@app.get("/api/portal/submissions")
def portal_submissions(request: Request):
    """The vendor's submissions with their status, feedback and the comments recruiters chose to share."""
    user = _vendor_ctx(request)
    with db() as conn:
        rows = conn.execute(
            "SELECT m.id, m.status, m.feedback, m.submitted_at, m.updated_at, q.id AS requirement_id, q.req_id, "
            "q.title, q.location, r.id AS resume_id, r.name AS candidate, r.filename "
            "FROM matches m JOIN requirements q ON q.id = m.requirement_id JOIN resumes r ON r.id = m.resume_id "
            "WHERE m.vendor_id = ? ORDER BY COALESCE(m.updated_at, m.submitted_at) DESC, m.id DESC",
            (user["vendor_id"],),
        ).fetchall()
        shared = conn.execute(
            "SELECT c.match_id, c.author_name, c.body, c.created_at FROM comments c JOIN matches m ON m.id = c.match_id "
            "WHERE m.vendor_id = ? AND c.visibility = 'vendor' ORDER BY c.id", (user["vendor_id"],),
        ).fetchall()
    notes: dict[int, list[dict]] = {}
    for c in shared:
        notes.setdefault(c["match_id"], []).append({"author": c["author_name"], "body": c["body"], "at": c["created_at"]})
    items, counts = [], {}
    for r in rows:
        d = dict(r)
        d["comments"] = notes.get(d["id"], [])
        counts[d["status"]] = counts.get(d["status"], 0) + 1
        items.append(d)
    return {"summary": counts, "items": items}


# ---------- admin: audit trail and vendor performance ----------
@app.get("/api/admin/audit")
def admin_audit(limit: int = 200, q: str = ""):
    limit = max(1, min(limit, 1000))
    args: list = []
    sql = "SELECT id, at, user_name, role, action, detail FROM audit_log"
    if q.strip():
        sql += " WHERE action LIKE ? OR detail LIKE ? OR user_name LIKE ?"
        args = [f"%{q.strip()}%"] * 3
    with db() as conn:
        rows = conn.execute(sql + " ORDER BY id DESC LIMIT ?", args + [limit]).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/admin/vendor-report")
def admin_vendor_report():
    with db() as conn:
        rows = conn.execute(
            """
            SELECT v.id, v.name,
                   (SELECT COUNT(*) FROM resumes r WHERE r.owner_vendor_id = v.id) AS profiles,
                   COUNT(m.id) AS submissions,
                   COALESCE(SUM(CASE WHEN m.status IN ('shortlisted','interview','offered','placed') THEN 1 ELSE 0 END), 0) AS shortlisted,
                   COALESCE(SUM(CASE WHEN m.status = 'placed' THEN 1 ELSE 0 END), 0) AS placed,
                   COALESCE(SUM(CASE WHEN m.status = 'rejected' THEN 1 ELSE 0 END), 0) AS rejected,
                   COALESCE(SUM(CASE WHEN m.status IN ('pending','screening','on_hold') THEN 1 ELSE 0 END), 0) AS in_review,
                   ROUND(AVG(m.score), 1) AS avg_score
            FROM vendors v LEFT JOIN matches m ON m.vendor_id = v.id
            GROUP BY v.id ORDER BY submissions DESC, v.name COLLATE NOCASE
            """
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["shortlist_rate"] = round(d["shortlisted"] / d["submissions"] * 100) if d["submissions"] else 0
        out.append(d)
    return out



@app.get("/api/matches/summary")
def match_summary(requirement_id: int):
    with db() as conn:
        rows = conn.execute(
            "SELECT score, status, missing_skills, match_details FROM matches WHERE requirement_id = ?",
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
        "strong_matches": sum(1 for r in rows if _stored_strong(r)),
        "top_missing": [{"skill": s, "count": c} for s, c in top],
    }
# ============================================================
# PIPELINE REPORTING
# ============================================================

import csv
import io
from datetime import datetime


def _csv_cell(value):
    """Protect CSV exports against spreadsheet formula injection."""
    text = "" if value is None else str(value)

    if text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text

    return text


def pipeline_report():
    """Build recruitment pipeline statistics from saved matches."""

    with db() as conn:

        requirements = conn.execute("""
            SELECT id, req_id, title, customer, status
            FROM requirements
            WHERE LOWER(TRIM(COALESCE(status, ''))) IN ('', 'open', 'urgent')
            ORDER BY id
        """).fetchall()

        candidate_profiles = conn.execute("""
            SELECT COUNT(*) AS total FROM resumes
        """).fetchone()["total"]

        rows = conn.execute("""
            SELECT
                m.id,
                m.requirement_id,
                m.resume_id,
                m.score,
                m.status,
                m.source,
                m.submitted_at,
                m.updated_at
            FROM matches m
            INNER JOIN requirements q
                ON q.id = m.requirement_id
            WHERE LOWER(TRIM(COALESCE(q.status, '')))
                IN ('', 'open', 'urgent')
        """).fetchall()

    stages = [
        {"key": "pending", "label": "Pending", "count": 0},
        {"key": "screening", "label": "Screening", "count": 0},
        {"key": "shortlisted", "label": "Shortlisted", "count": 0},
        {"key": "interview", "label": "Interview", "count": 0},
        {"key": "offered", "label": "Offered", "count": 0},
        {"key": "placed", "label": "Placed", "count": 0},
        {"key": "on_hold", "label": "On Hold", "count": 0},
        {"key": "rejected", "label": "Rejected", "count": 0},
        {"key": "withdrawn", "label": "Withdrawn", "count": 0},
    ]

    stage_lookup = {s["key"]: s for s in stages}

    requirement_results = []

    for req in requirements:

        req_matches = [
            m for m in rows
            if m["requirement_id"] == req["id"]
        ]

        status_counts = {}

        for match in req_matches:
            status = (match["status"] or "pending").lower()
            status_counts[status] = status_counts.get(status, 0) + 1

            if status in stage_lookup:
                stage_lookup[status]["count"] += 1

        scores = [
            float(m["score"] or 0)
            for m in req_matches
        ]

        shortlisted = sum(
            status_counts.get(s, 0)
            for s in ("shortlisted", "interview", "offered", "placed")
        )

        submitted = sum(
            1 for m in req_matches
            if m["source"] != "recruiter" or m["submitted_at"]
        )

        requirement_results.append({
            "requirement_id": req["id"],
            "req_id": req["req_id"] or "",
            "title": req["title"],
            "customer": req["customer"] or "",
            "pairs": len(req_matches),
            "shortlisted": shortlisted,
            "submitted": submitted,
            "interviews": status_counts.get("interview", 0),
            "selected": status_counts.get("placed", 0),
            "rejected": status_counts.get("rejected", 0),
            "average_score": round(
                sum(scores) / len(scores), 1
            ) if scores else 0,
        })

    all_scores = [
        float(m["score"] or 0)
        for m in rows
    ]

    submitted_total = sum(
        1 for m in rows
        if m["source"] != "recruiter" or m["submitted_at"]
    )

    shortlisted_total = sum(
        stage_lookup[s]["count"]
        for s in ("shortlisted", "interview", "offered", "placed")
    )

    valid_days = []

    for match in rows:
        if not match["updated_at"]:
            continue

        try:
            updated = datetime.fromisoformat(
                match["updated_at"].replace("Z", "+00:00")
            )

            if updated.tzinfo:
                updated = updated.replace(tzinfo=None)

            days = max(
                0,
                (datetime.utcnow() - updated).days
            )

            valid_days.append(days)

        except (ValueError, TypeError):
            continue

    return {
        "open_requirements": len(requirements),
        "candidate_profiles": candidate_profiles,
        "pairs_evaluated": len(rows),
        "shortlisted": shortlisted_total,
        "submitted": submitted_total,
        "interviews": stage_lookup["interview"]["count"],
        "selected": stage_lookup["placed"]["count"],
        "average_score": round(
            sum(all_scores) / len(all_scores), 1
        ) if all_scores else 0,
        "average_days_in_stage": round(
            sum(valid_days) / len(valid_days), 1
        ) if valid_days else 0,
        "stages": stages,
        "requirements": requirement_results,
    }


def match_matrix():
    """Return saved candidate matches grouped by open requirement."""

    with db() as conn:

        requirements = conn.execute("""
            SELECT id, req_id, title, customer
            FROM requirements
            WHERE LOWER(TRIM(COALESCE(status, '')))
                IN ('', 'open', 'urgent')
            ORDER BY id
        """).fetchall()

        candidates = conn.execute("""
            SELECT id, name, filename
            FROM resumes
            ORDER BY id
        """).fetchall()

        matches = conn.execute("""
            SELECT requirement_id, resume_id, score
            FROM matches
        """).fetchall()

    requirement_data = [
        {
            "id": r["id"],
            "req_id": r["req_id"] or "",
            "title": r["title"],
            "customer": r["customer"] or "",
        }
        for r in requirements
    ]

    candidate_data = []

    for candidate in candidates:

        candidate_matches = {}

        for match in matches:
            if match["resume_id"] == candidate["id"]:
                candidate_matches[str(match["requirement_id"])] = {
                    "score": match["score"]
                }

        candidate_data.append({
            "id": candidate["id"],
            "name": candidate["name"] or candidate["filename"],
            "matches": candidate_matches,
        })

    return {
        "requirements": requirement_data,
        "candidates": candidate_data,
    }


@app.get("/api/pipeline/report")
def get_pipeline_report():
    return pipeline_report()


@app.get("/api/pipeline/export")
def export_pipeline_report():

    report = pipeline_report()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Requirement ID",
        "Requirement",
        "Customer",
        "Pairs Evaluated",
        "Shortlisted",
        "Submitted",
        "Interviews",
        "Selected",
        "Rejected",
        "Average Score",
    ])

    for item in report["requirements"]:

        writer.writerow([
            _csv_cell(item["req_id"]),
            _csv_cell(item["title"]),
            _csv_cell(item["customer"]),
            item["pairs"],
            item["shortlisted"],
            item["submitted"],
            item["interviews"],
            item["selected"],
            item["rejected"],
            item["average_score"],
        ])

    output.seek(0)

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition":
                'attachment; filename="talentflow-pipeline.csv"'
        },
    )