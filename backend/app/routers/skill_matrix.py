"""TalentFlow Phase 1: JD-driven skill matrix generation and approval."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/skill-matrix", tags=["AI Skill Matrix"])
DB_PATH = Path(__file__).resolve().parents[2] / "talentflow.db"

SKILL_CATALOG = {
    "Programming": ["Embedded C", "C++", "C", "Python", "Java", "JavaScript", "TypeScript", "SQL", "CAPL", "Perl", "Shell scripting"],
    "Automotive": ["AUTOSAR", "BSW", "MCAL", "RTE", "Adaptive AUTOSAR", "Embedded Linux", "Functional Safety", "ADAS", "Powertrain"],
    "Protocols": ["CAN FD", "CAN", "LIN", "FlexRay", "UDS", "DoIP", "J1939", "Ethernet", "TCP/IP", "MQTT", "Modbus", "I2C", "SPI", "UART"],
    "Testing": ["HIL Testing", "SIL Testing", "MIL Testing", "Test Automation", "Unit Testing", "Integration Testing", "System Testing", "Validation", "Verification", "Robot Framework", "Selenium", "Playwright"],
    "Tools": ["CANoe", "CANalyzer", "CANape", "dSPACE", "INCA", "Lauterbach", "TraceTronic", "Jenkins", "GitLab", "Git", "DOORS", "JIRA", "Vector DaVinci"],
    "Platforms": [
        "Linux", "Ubuntu Linux", "Red Hat Linux", "Linux Administration", "Linux Server Administration",
        "Linux Web Application Servers", "QNX", "FreeRTOS", "Yocto", "Docker", "Kubernetes", "Azure", "AWS",
    ],
    "DevOps": [
        "DevOps", "Bash Scripting", "Shell Scripting", "Python Automation", "Networking Fundamentals",
        "Network Troubleshooting", "TCP/IP", "DNS", "SSH", "Firewall", "Nginx", "Apache",
        "TLS/SSL", "SSL/TLS", "Server Security", "Configuration Management", "Ansible", "Puppet", "Chef",
        "Git", "CI/CD", "Jenkins", "GitLab CI", "GitHub Actions", "Containerization", "Monitoring",
        "Prometheus", "Grafana", "Log Management", "Patch Management", "Linux Troubleshooting",
        "System Troubleshooting", "Application Server Administration", "Web Server Administration",
    ],
    "Standards": ["ASPICE", "ISO 26262", "ISO 21434", "MISRA C", "ISO 14229"],
    "Engineering": ["Debugging", "Software Architecture", "Software Integration", "Requirements Engineering", "Agile", "Scrum"],
}


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _ensure_schema():
    with _connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS skill_matrices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            requirement_id INTEGER NOT NULL REFERENCES requirements(id) ON DELETE CASCADE,
            version INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Draft',
            provider TEXT NOT NULL DEFAULT 'local-rules',
            model TEXT NOT NULL DEFAULT '',
            total_weight REAL NOT NULL DEFAULT 100,
            created_at TEXT NOT NULL,
            approved_at TEXT DEFAULT '',
            approved_by TEXT DEFAULT '',
            source_snapshot TEXT DEFAULT '',
            UNIQUE(requirement_id, version)
        );
        CREATE TABLE IF NOT EXISTS skill_matrix_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            matrix_id INTEGER NOT NULL REFERENCES skill_matrices(id) ON DELETE CASCADE,
            skill_name TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Technical',
            importance TEXT NOT NULL DEFAULT 'Mandatory',
            weight REAL NOT NULL DEFAULT 0,
            minimum_proficiency INTEGER NOT NULL DEFAULT 3,
            description TEXT DEFAULT '',
            synonyms TEXT DEFAULT '[]',
            source_evidence TEXT DEFAULT '',
            confidence REAL NOT NULL DEFAULT 0.5
        );
        CREATE TABLE IF NOT EXISTS ai_analysis_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            requirement_id INTEGER NOT NULL,
            matrix_id INTEGER,
            provider TEXT NOT NULL,
            model TEXT DEFAULT '',
            status TEXT NOT NULL,
            error TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS skill_matrix_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            matrix_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            detail TEXT DEFAULT '',
            user_id INTEGER,
            user_name TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );
        """)


_ensure_schema()


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _categorize(skill: str) -> str:
    for category, terms in SKILL_CATALOG.items():
        if any(skill.lower() == term.lower() for term in terms):
            return category
    return "Technical"


def _evidence(text: str, skill: str) -> str:
    m = re.search(re.escape(skill), text, re.I)
    if not m:
        return ""
    return text[max(0, m.start()-90):min(len(text), m.end()+110)].replace("\n", " ").strip()


def _local_matrix(text: str, mandatory_text: str, desirable_text: str) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for category, terms in SKILL_CATALOG.items():
        for skill in terms:
            if re.search(r"(?<![A-Za-z0-9])" + re.escape(skill) + r"(?![A-Za-z0-9])", text, re.I):
                is_desirable = bool(re.search(r"\b(preferred|desirable|good to have|added advantage|optional)\b", _evidence(text, skill), re.I))
                if desirable_text and re.search(re.escape(skill), desirable_text, re.I):
                    is_desirable = True
                if mandatory_text and re.search(re.escape(skill), mandatory_text, re.I):
                    is_desirable = False
                found[skill] = {"skill_name": skill, "category": category, "importance": "Desirable" if is_desirable else "Mandatory",
                                "minimum_proficiency": 3 if is_desirable else 3, "description": "Extracted from the saved JD; recruiter to confirm.",
                                "synonyms": [], "source_evidence": _evidence(text, skill), "confidence": 0.65}
    # The skills the recruiter typed into the requirement always count, even when they are not in the built-in
    # catalog above (Airflow, WPS/PQR, SAP FICO ...). Their lists also decide mandatory versus desirable.
    def _names(raw: str) -> list[str]:
        names: list[str] = []
        for part in re.split(r"[,;|\n]", raw or ""):
            name = part.strip()
            if name and name.lower() not in {n.lower() for n in names}:
                names.append(name)
        return names

    lowered = {k.lower(): k for k in found}
    for importance, raw in (("Desirable", desirable_text), ("Mandatory", mandatory_text)):  # mandatory wins if listed twice
        for name in _names(raw):
            key = lowered.get(name.lower())
            if key:
                found[key]["importance"], found[key]["confidence"] = importance, 0.9
                continue
            found[name] = {"skill_name": name, "category": _categorize(name), "importance": importance,
                           "minimum_proficiency": 3, "description": "From the requirement's skill list; recruiter to confirm.",
                           "synonyms": [], "source_evidence": name, "confidence": 0.9}
            lowered[name.lower()] = name
    if not found:
        return []
    mandatory = [x for x in found.values() if x["importance"] == "Mandatory"]
    desirable = [x for x in found.values() if x["importance"] == "Desirable"]
    # Reserve 70% for mandatory and 30% for desirable; redistribute if one group is empty.
    if mandatory and desirable:
        for x in mandatory: x["weight"] = round(70 / len(mandatory), 2)
        for x in desirable: x["weight"] = round(30 / len(desirable), 2)
    elif mandatory:
        for x in mandatory: x["weight"] = round(100 / len(mandatory), 2)
    else:
        for x in desirable: x["weight"] = round(100 / len(desirable), 2)
    items = list(found.values())
    if items:
        items[-1]["weight"] = round(items[-1]["weight"] + 100 - sum(x["weight"] for x in items), 2)
    return items


def _openai_matrix(text: str) -> tuple[list[dict[str, Any]], str]:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        return [], ""
    model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
    prompt = """Analyze this job description and return JSON only: {\"skills\":[{\"skill_name\":string,\"category\":string,\"importance\":\"Mandatory\"|\"Desirable\",\"weight\":number,\"minimum_proficiency\":1-5,\"description\":string,\"synonyms\":[],\"source_evidence\":string,\"confidence\":0-1}]}. Include only explicit or clearly implied job skills. Distinguish mandatory from desirable using JD wording. Weights must total 100; propose 70% mandatory and 30% desirable when both exist, otherwise distribute 100%. Do not invent skills or evidence.\nJD:\n""" + text[:24000]
    payload = json.dumps({"model": model, "response_format": {"type": "json_object"}, "messages": [
        {"role": "system", "content": "You are a careful technical recruitment JD analyst. Never invent requirements."},
        {"role": "user", "content": prompt}], "temperature": 0.1}).encode()
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=payload,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            result = json.loads(response.read().decode())
        content = result["choices"][0]["message"]["content"]
        data = json.loads(content)
        items = data.get("skills", [])
        if not isinstance(items, list) or not items:
            raise ValueError("OpenAI returned an empty skill list")
        return items, model
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(502, f"OpenAI JD analysis failed: {str(exc)[:250]}") from exc


def _validate_items(items):
    cleaned, seen = [], set()
    for item in items:
        name = str(item.get("skill_name", "")).strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        importance = "Desirable" if str(item.get("importance", "Mandatory")).lower() == "desirable" else "Mandatory"
        weight = max(0.0, float(item.get("weight", 0)))
        prof = max(1, min(5, int(item.get("minimum_proficiency", 3))))
        confidence = max(0.0, min(1.0, float(item.get("confidence", 0.5))))
        cleaned.append({"skill_name": name, "category": str(item.get("category") or _categorize(name))[:80],
            "importance": importance, "weight": weight, "minimum_proficiency": prof,
            "description": str(item.get("description", ""))[:1000],
            "synonyms": json.dumps(item.get("synonyms", []) if isinstance(item.get("synonyms", []), list) else []),
            "source_evidence": str(item.get("source_evidence", ""))[:1000], "confidence": confidence})
    if not cleaned:
        raise HTTPException(422, "No identifiable skills were found in this JD. Please check the requirement description and skills fields.")
    total = sum(x["weight"] for x in cleaned)
    if total <= 0:
        each = round(100 / len(cleaned), 2)
        for x in cleaned: x["weight"] = each
    else:
        for x in cleaned: x["weight"] = round(x["weight"] * 100 / total, 2)
    cleaned[-1]["weight"] = round(cleaned[-1]["weight"] + 100 - sum(x["weight"] for x in cleaned), 2)
    return cleaned


def _matrix_dict(conn, matrix_id: int):
    row = conn.execute("SELECT * FROM skill_matrices WHERE id=?", (matrix_id,)).fetchone()
    if not row: return None
    result = dict(row)
    items = conn.execute("SELECT * FROM skill_matrix_items WHERE matrix_id=? ORDER BY id", (matrix_id,)).fetchall()
    result["skills"] = []
    for item in items:
        d = dict(item)
        try: d["synonyms"] = json.loads(d.get("synonyms") or "[]")
        except Exception: d["synonyms"] = []
        result["skills"].append(d)
    return result


@router.post("/analyze/{requirement_id}")
def analyze_requirement(requirement_id: int):
    with _connect() as conn:
        req = conn.execute("SELECT * FROM requirements WHERE id=?", (requirement_id,)).fetchone()
        if not req: raise HTTPException(404, "Requirement not found")
        r = dict(req)
        fields = ["title", "skills", "desirable_skills", "description", "responsibilities", "project_domain", "education_experience_requirements", "deliverables", "acceptance_criteria"]
        text = "\n".join(f"{field.replace('_',' ').title()}: {r.get(field) or ''}" for field in fields if r.get(field))
        if len(text.strip()) < 20: raise HTTPException(422, "This requirement has insufficient JD content. Add skills or a job description before analysis.")
        mandatory_text = str(r.get("skills") or "")
        desirable_text = str(r.get("desirable_skills") or "")
        try:
            items, model = _openai_matrix(text)
            provider = "openai" if items else "local-rules"
            if not items: items = _local_matrix(text, mandatory_text, desirable_text)
            items = _validate_items(items)
            version = conn.execute("SELECT COALESCE(MAX(version),0)+1 FROM skill_matrices WHERE requirement_id=?", (requirement_id,)).fetchone()[0]
            conn.execute("UPDATE skill_matrices SET status='Superseded' WHERE requirement_id=? AND status IN ('Draft','Pending Review','Approved')", (requirement_id,))
            cur = conn.execute("INSERT INTO skill_matrices(requirement_id,version,status,provider,model,total_weight,created_at,source_snapshot) VALUES(?,?,'Pending Review',?,?,?,?,?)",
                (requirement_id, version, provider, model, 100, _now(), text[:24000]))
            matrix_id = cur.lastrowid
            for item in items:
                conn.execute("INSERT INTO skill_matrix_items(matrix_id,skill_name,category,importance,weight,minimum_proficiency,description,synonyms,source_evidence,confidence) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (matrix_id,item["skill_name"],item["category"],item["importance"],item["weight"],item["minimum_proficiency"],item["description"],item["synonyms"],item["source_evidence"],item["confidence"]))
            conn.execute("INSERT INTO ai_analysis_runs(requirement_id,matrix_id,provider,model,status,created_at) VALUES(?,?,?,?,?,?)",
                (requirement_id,matrix_id,provider,model,"success",_now()))
            return _matrix_dict(conn, matrix_id)
        except HTTPException as exc:
            conn.execute("INSERT INTO ai_analysis_runs(requirement_id,provider,status,error,created_at) VALUES(?,?,?,?,?)",
                (requirement_id,"openai" if os.getenv("OPENAI_API_KEY") else "local-rules","failed",str(exc.detail),_now()))
            raise


@router.get("/{requirement_id}")
def get_matrix(requirement_id: int):
    with _connect() as conn:
        row = conn.execute("SELECT id FROM skill_matrices WHERE requirement_id=? ORDER BY version DESC LIMIT 1", (requirement_id,)).fetchone()
        return _matrix_dict(conn, row["id"]) if row else {"requirement_id": requirement_id, "status": "Not generated", "skills": []}


class SkillItemUpdate(BaseModel):
    id: int | None = None
    skill_name: str = Field(min_length=1, max_length=120)
    category: str = "Technical"
    importance: str = "Mandatory"
    weight: float = Field(ge=0, le=100)
    minimum_proficiency: int = Field(default=3, ge=1, le=5)
    description: str = ""
    synonyms: list[str] = []

class MatrixUpdate(BaseModel):
    skills: list[SkillItemUpdate]


@router.put("/{matrix_id}")
def update_matrix(matrix_id: int, body: MatrixUpdate):
    if not body.skills: raise HTTPException(422, "At least one skill is required")
    if abs(sum(x.weight for x in body.skills) - 100) > 0.02: raise HTTPException(422, "Skill weights must total 100%")
    with _connect() as conn:
        matrix = conn.execute("SELECT status FROM skill_matrices WHERE id=?", (matrix_id,)).fetchone()
        if not matrix: raise HTTPException(404, "Skill matrix not found")
        if matrix["status"] == "Approved": raise HTTPException(409, "Approved matrix is locked. Regenerate a new version to make changes.")
        conn.execute("DELETE FROM skill_matrix_items WHERE matrix_id=?", (matrix_id,))
        for x in body.skills:
            conn.execute("INSERT INTO skill_matrix_items(matrix_id,skill_name,category,importance,weight,minimum_proficiency,description,synonyms) VALUES(?,?,?,?,?,?,?,?)",
                (matrix_id,x.skill_name.strip(),x.category,x.importance,x.weight,x.minimum_proficiency,x.description,json.dumps(x.synonyms)))
        return _matrix_dict(conn, matrix_id)


@router.post("/{matrix_id}/approve")
def approve_matrix(matrix_id: int, request: Request):
    with _connect() as conn:
        matrix = conn.execute("SELECT * FROM skill_matrices WHERE id=?", (matrix_id,)).fetchone()
        if not matrix: raise HTTPException(404, "Skill matrix not found")
        if matrix["status"] == "Approved": return _matrix_dict(conn, matrix_id)
        total = conn.execute("SELECT COALESCE(SUM(weight),0) FROM skill_matrix_items WHERE matrix_id=?", (matrix_id,)).fetchone()[0]
        count = conn.execute("SELECT COUNT(*) FROM skill_matrix_items WHERE matrix_id=?", (matrix_id,)).fetchone()[0]
        if not count or abs(total-100) > 0.02: raise HTTPException(422, "Cannot approve: skill weights must total 100% and at least one skill is required")
        conn.execute("UPDATE skill_matrices SET status='Approved',approved_at=? WHERE id=?", (_now(), matrix_id))
        user = getattr(request.state, "user", None) or {}
        conn.execute("INSERT INTO skill_matrix_audit(matrix_id,action,detail,user_id,user_name,created_at) VALUES(?,?,?,?,?,?)",
            (matrix_id,"approved","Recruiter approved skill matrix",user.get("id"),user.get("name", ""),_now()))
        return _matrix_dict(conn, matrix_id)

# ---------------------------------------------------------------------------
# Candidate evaluation: multiple resumes can be evaluated against the same or
# different approved JD matrices. Local evidence scoring is used until a cloud
# evaluation provider is configured. Each result is tied to a matrix version.
# ---------------------------------------------------------------------------

def _ensure_evaluation_schema():
    with _connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS candidate_skill_evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            resume_id INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
            requirement_id INTEGER NOT NULL REFERENCES requirements(id) ON DELETE CASCADE,
            matrix_id INTEGER NOT NULL REFERENCES skill_matrices(id) ON DELETE CASCADE,
            overall_score REAL NOT NULL DEFAULT 0,
            recommendation TEXT NOT NULL DEFAULT 'Hold',
            evaluated_by TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(resume_id, requirement_id, matrix_id)
        );
        CREATE TABLE IF NOT EXISTS candidate_skill_evaluation_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            evaluation_id INTEGER NOT NULL REFERENCES candidate_skill_evaluations(id) ON DELETE CASCADE,
            skill_name TEXT NOT NULL,
            category TEXT DEFAULT '',
            importance TEXT DEFAULT 'Mandatory',
            weight REAL DEFAULT 0,
            rating INTEGER NOT NULL DEFAULT 0,
            evidence TEXT DEFAULT '',
            evidence_level TEXT DEFAULT 'No evidence'
        );
        CREATE INDEX IF NOT EXISTS idx_candidate_eval_resume ON candidate_skill_evaluations(resume_id);
        CREATE INDEX IF NOT EXISTS idx_candidate_eval_requirement ON candidate_skill_evaluations(requirement_id);
        """)


_ensure_evaluation_schema()


class EvaluationPair(BaseModel):
    resume_id: int = Field(gt=0)
    requirement_id: int = Field(gt=0)


class BulkEvaluationRequest(BaseModel):
    pairs: list[EvaluationPair] = Field(min_length=1, max_length=200)


def _skill_terms(skill: dict[str, Any]) -> list[str]:
    terms = [str(skill.get("skill_name") or "").strip()]
    try:
        synonyms = json.loads(skill.get("synonyms") or "[]") if isinstance(skill.get("synonyms"), str) else skill.get("synonyms") or []
        if isinstance(synonyms, list):
            terms.extend(str(x).strip() for x in synonyms if str(x).strip())
    except Exception:
        pass
    # Exact skill phrase first; avoid adding broad, ambiguous fragments.
    return list(dict.fromkeys(x for x in terms if len(x) >= 2))


def _resume_skill_evidence(resume_text: str, skill: dict[str, Any]) -> tuple[int, str, str]:
    text = resume_text or ""
    hits = []
    for term in _skill_terms(skill):
        pattern = re.compile(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", re.I)
        for match in pattern.finditer(text):
            hits.append((match.start(), match.end(), term))
    if not hits:
        return 0, "", "No evidence"
    hits.sort()
    excerpts, last_start = [], -10000
    for start, end, term in hits:
        if start - last_start < 100:
            continue
        excerpts.append(re.sub(r"\s+", " ", text[max(0, start-130):min(len(text), end+180)]).strip())
        last_start = start
        if len(excerpts) == 4:
            break
    # Rate only the context around this skill, not generic activity elsewhere in the CV.
    action_words = ("developed", "implemented", "configured", "integrated", "validated", "tested", "debugged", "automated", "designed", "maintained", "executed", "analysed", "analyzed", "troubleshot")
    practical_contexts = sum(1 for excerpt in excerpts if any(word in excerpt.lower() for word in action_words))
    if practical_contexts >= 3 and len(excerpts) >= 3:
        rating, level = 5, "Detailed evidence in multiple resume sections"
    elif practical_contexts >= 2:
        rating, level = 4, "Practical evidence in multiple contexts"
    elif practical_contexts == 1:
        rating, level = 3, "Skill linked to a project/task statement"
    elif len(hits) >= 2:
        rating, level = 2, "Repeated mention; practical depth unclear"
    else:
        rating, level = 1, "Mention only; practical depth unclear"
    return rating, " | ".join(excerpts), level


def _evaluate_resume_against_matrix(resume: dict, requirement_id: int, matrix: dict) -> dict:
    skill_results = []
    weighted_total = 0.0
    mandatory_ratings = []
    mandatory_missing = []
    for skill in matrix["skills"]:
        rating, evidence, evidence_level = _resume_skill_evidence(resume.get("text") or "", skill)
        weight = float(skill.get("weight") or 0)
        weighted_total += rating * weight / 100.0
        importance = skill.get("importance") or "Mandatory"
        if importance == "Mandatory":
            mandatory_ratings.append(rating)
            if rating == 0:
                mandatory_missing.append(skill.get("skill_name"))
        skill_results.append({
            "skill_name": skill.get("skill_name"), "category": skill.get("category"),
            "importance": importance, "weight": weight, "rating": rating,
            "evidence": evidence, "evidence_level": evidence_level,
        })
    mandatory_avg = sum(mandatory_ratings) / len(mandatory_ratings) if mandatory_ratings else 0
    # Missing mandatory evidence results in HOLD rather than automatic rejection:
    # absence from a resume is not proof that the candidate lacks the skill.
    if mandatory_missing:
        recommendation = "Hold"
    elif weighted_total >= 3.5 and mandatory_avg >= 3:
        recommendation = "Select"
    elif weighted_total < 2.5:
        recommendation = "Reject"
    else:
        recommendation = "Hold"
    return {"resume_id": resume["id"], "candidate_name": resume.get("name") or resume.get("filename"),
            "filename": resume.get("filename"), "requirement_id": requirement_id,
            "requirement_title": matrix.get("requirement_title", ""), "matrix_id": matrix["id"],
            "matrix_version": matrix["version"], "overall_score": round(weighted_total, 2),
            "recommendation": recommendation, "mandatory_missing": mandatory_missing,
            "skills": skill_results}


@router.post("/evaluate-bulk")
def evaluate_bulk(body: BulkEvaluationRequest, request: Request):
    results = []
    with _connect() as conn:
        user = getattr(request.state, "user", None) or {}
        for pair in body.pairs:
            resume_row = conn.execute("SELECT * FROM resumes WHERE id=?", (pair.resume_id,)).fetchone()
            if not resume_row:
                results.append({"resume_id": pair.resume_id, "requirement_id": pair.requirement_id, "error": "Resume not found"})
                continue
            matrix_row = conn.execute("SELECT * FROM skill_matrices WHERE requirement_id=? AND status='Approved' ORDER BY version DESC LIMIT 1", (pair.requirement_id,)).fetchone()
            if not matrix_row:
                results.append({"resume_id": pair.resume_id, "requirement_id": pair.requirement_id, "error": "No approved skill matrix for this JD. Generate and approve the matrix first."})
                continue
            matrix = _matrix_dict(conn, matrix_row["id"])
            req = conn.execute("SELECT title FROM requirements WHERE id=?", (pair.requirement_id,)).fetchone()
            matrix["requirement_title"] = req["title"] if req else ""
            result = _evaluate_resume_against_matrix(dict(resume_row), pair.requirement_id, matrix)
            cur = conn.execute("""INSERT INTO candidate_skill_evaluations
                (resume_id,requirement_id,matrix_id,overall_score,recommendation,evaluated_by,created_at)
                VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(resume_id,requirement_id,matrix_id) DO UPDATE SET
                overall_score=excluded.overall_score,recommendation=excluded.recommendation,
                evaluated_by=excluded.evaluated_by,created_at=excluded.created_at""",
                (pair.resume_id,pair.requirement_id,matrix["id"],result["overall_score"],result["recommendation"],str(user.get("name") or ""),_now()))
            eval_row = conn.execute("SELECT id FROM candidate_skill_evaluations WHERE resume_id=? AND requirement_id=? AND matrix_id=?",
                (pair.resume_id,pair.requirement_id,matrix["id"])).fetchone()
            evaluation_id = eval_row["id"]
            conn.execute("DELETE FROM candidate_skill_evaluation_items WHERE evaluation_id=?", (evaluation_id,))
            for item in result["skills"]:
                conn.execute("""INSERT INTO candidate_skill_evaluation_items
                    (evaluation_id,skill_name,category,importance,weight,rating,evidence,evidence_level)
                    VALUES(?,?,?,?,?,?,?,?)""",
                    (evaluation_id,item["skill_name"],item["category"],item["importance"],item["weight"],item["rating"],item["evidence"],item["evidence_level"]))
            result["evaluation_id"] = evaluation_id
            results.append(result)
    return {"count": len(results), "results": results}

