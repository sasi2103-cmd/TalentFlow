"""Candidate profile listing, editing and skill-wise search for TalentFlow."""
import re
import sqlite3
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

DB_PATH = Path(__file__).resolve().parent.parent / "talentflow.db"
router = APIRouter()


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def _migrate(c):
    cols = {r["name"] for r in c.execute("PRAGMA table_info(resumes)")}
    if not cols:
        return
    for col, ddl in [
        ("primary_skill", "TEXT DEFAULT ''"),
        ("secondary_skills", "TEXT DEFAULT ''"),
        ("category", "TEXT DEFAULT ''"),
        ("profile_set", "INTEGER DEFAULT 0"),
    ]:
        if col not in cols:
            c.execute(f"ALTER TABLE resumes ADD COLUMN {col} {ddl}")


# Existing classification catalogue retained for backward compatibility.
RULES = [
    ("Automotive Embedded Testing & Automation", "Embedded Software Testing",
     {"hil": 3, "sil": 3, "canoe": 3, "test automation": 2, "uds": 1, "validation": 1, "test cases": 1}),
    ("Embedded C/C++ / Adaptive AUTOSAR", "AUTOSAR / Embedded Software",
     {"adaptive autosar": 4, "autosar": 3, "mcal": 3, "qnx": 2, "rtos": 1, "embedded c": 1}),
    ("Linux Kernel / Device Driver Development", "Embedded C / Automotive",
     {"device driver": 3, "kernel": 2, "device tree": 3, "bsp": 2, "android automotive": 2, "embedded c": 1}),
    ("Embedded Systems / Firmware Development", "Embedded Hardware",
     {"firmware": 3, "microcontroller": 2, "stm32": 2, "uart": 2, "i2c": 2, "pcb": 3,
      "schematic": 2, "sensor": 1, "iot": 1, "hardware": 1, "embedded": 1}),
    ("Embedded C / Automotive Development", "Embedded C / Automotive",
     {"embedded c": 3, "automotive": 2, "misra": 2, "can bus": 2, "rtos": 1}),
    ("QA / Manual & Automation Testing", "V&V / Testing",
     {"selenium": 3, "manual testing": 3, "test cases": 2, "regression": 1, "test plan": 1,
      "defect": 1, "verification": 1, "validation": 1, "qa": 1}),
    ("C# / .NET Full-Stack Development", ".NET / Full-Stack",
     {".net": 2, "c#": 2, "asp.net": 3, "blazor": 3, "entity framework": 2}),
    ("Python Backend Development", "Backend / Python",
     {"fastapi": 3, "django": 3, "flask": 3, "python": 1}),
    ("Java Backend Development", "Backend / Java",
     {"java": 2, "spring boot": 3, "hibernate": 2, "microservices": 1}),
    ("Angular / Frontend Development", "Frontend",
     {"angular": 3, "react": 3, "typescript": 1, "javascript": 1, "html": 1, "css": 1}),
    ("DevOps / Cloud Engineering", "DevOps / Cloud",
     {"docker": 2, "kubernetes": 3, "jenkins": 2, "terraform": 3, "ansible": 2, "aws": 1, "azure": 1, "ci/cd": 1}),
    ("Data / Analytics", "Data / Analytics",
     {"power bi": 3, "tableau": 3, "data analysis": 2, "sql": 1, "excel": 1}),
]

SKILLS = [
    "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", ".NET", "ASP.NET Core", "Blazor",
    "Angular", "React", "SQL Server", "SQL", "REST API", "FastAPI", "Django", "Flask",
    "Spring Boot", "Microservices", "Docker", "Kubernetes", "AWS", "Azure", "Azure DevOps",
    "Jenkins", "CI/CD", "Git", "Linux", "AUTOSAR", "CAN", "UDS", "LIN", "RTOS", "QNX",
    "Android", "Linux Kernel", "Device Driver", "Device Tree", "UART", "SPI", "I2C", "ARM",
    "STM32", "Embedded C", "HIL", "SIL", "Test Automation", "Selenium", "CANoe",
    "Unit Testing", "Power BI", "Excel", "PCB Design", "IoT", "Camera Validation",
]
CASE_SENSITIVE = {"CAN", "UDS", "LIN", "ARM", "SPI", "HIL", "SIL"}


def _count(term: str, text: str, flags: int = re.I) -> int:
    pattern = r"(?<![\w])" + re.escape(term) + r"(?![\w])"
    return len(re.findall(pattern, text, flags))


def classify(text: str):
    low = text.lower()
    best, best_score = None, 0.0
    for primary, category, kws in RULES:
        score = sum(min(_count(k, low), 3) * w for k, w in kws.items())
        if score > best_score:
            best, best_score = (primary, category), score
    return best if best and best_score >= 2 else ("General / Unclassified", "Unclassified")


def top_skills(text: str, limit: int = 8):
    found = []
    for skill in SKILLS:
        n = _count(skill, text, 0 if skill in CASE_SENSITIVE else re.I)
        if n:
            found.append((n, skill))
    found.sort(key=lambda x: -x[0])
    names = [s for _, s in found]
    if "SQL Server" in names and "SQL" in names:
        names.remove("SQL")
    return names[:limit]


def _auto_fill(c):
    rows = c.execute("SELECT id, text FROM resumes WHERE profile_set = 0").fetchall()
    for r in rows:
        text = r["text"] or ""
        primary, category = classify(text)
        c.execute(
            "UPDATE resumes SET primary_skill = ?, secondary_skills = ?, category = ?, profile_set = 1 "
            "WHERE id = ?",
            (primary, ", ".join(top_skills(text)), category, r["id"]),
        )


def _skill_key(value: str) -> str:
    """Normalize a stored/query skill without substring or fuzzy matching."""
    return re.sub(r"\s+", " ", (value or "").strip()).casefold()


def _split_skills(value):
    if isinstance(value, list):
        raw = value
    else:
        raw = (value or "").split(",")
    return [str(s).strip() for s in raw if str(s).strip()]


class ProfileUpdate(BaseModel):
    primary_skill: Optional[str] = None
    secondary_skills: Optional[str] = None  # comma separated
    category: Optional[str] = None


@router.get("/api/profiles")
def list_profiles():
    c = _conn()
    try:
        _migrate(c)
        _auto_fill(c)
        c.commit()
        rows = c.execute(
            "SELECT id, filename, name, email, phone, experience_years, uploaded_at, "
            "primary_skill, secondary_skills, category FROM resumes ORDER BY name COLLATE NOCASE"
        ).fetchall()
    finally:
        c.close()
    out = []
    for r in rows:
        d = dict(r)
        d["secondary_skills"] = _split_skills(d.get("secondary_skills"))
        out.append(d)
    return out


@router.get("/api/profiles/search")
def search_profiles(
    q: str = Query(default="", description="Comma-separated exact skill names"),
    match_mode: str = Query(default="any", pattern="^(any|all)$"),
    category: str = "",
    min_experience: Optional[float] = Query(default=None, ge=0),
    max_experience: Optional[float] = Query(default=None, ge=0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    sort_by: str = Query(default="name", pattern="^(name|experience_years|uploaded_at)$"),
    sort_order: str = Query(default="asc", pattern="^(asc|desc)$"),
):
    """Search stored primary/secondary skill fields. No resume parsing or LLM call occurs here."""
    requested_raw = _split_skills(q)
    requested_pairs = []
    seen_requested = set()
    for skill in requested_raw:
        key = _skill_key(skill)
        if key and key not in seen_requested:
            requested_pairs.append((skill, key))
            seen_requested.add(key)
    requested = [skill for skill, _ in requested_pairs]
    requested_keys = [key for _, key in requested_pairs]
    if min_experience is not None and max_experience is not None and min_experience > max_experience:
        raise HTTPException(400, "Minimum experience cannot exceed maximum experience")

    c = _conn()
    try:
        _migrate(c)
        _auto_fill(c)
        c.commit()
        rows = c.execute(
            "SELECT id, filename, name, email, phone, experience_years, uploaded_at, "
            "primary_skill, secondary_skills, category FROM resumes"
        ).fetchall()
    finally:
        c.close()

    results = []
    for row in rows:
        item = dict(row)
        primary = (item.get("primary_skill") or "").strip()
        secondary = _split_skills(item.get("secondary_skills"))
        stored_keys = {_skill_key(s) for s in ([primary] if primary else []) + secondary}
        matched = [skill for skill, key in zip(requested, requested_keys) if key in stored_keys]
        if requested_keys:
            if match_mode == "all" and len(set(requested_keys)) != len(set(_skill_key(s) for s in matched)):
                continue
            if match_mode == "any" and not matched:
                continue
        exp = item.get("experience_years")
        try:
            exp_value = float(exp) if exp is not None else 0.0
        except (TypeError, ValueError):
            exp_value = 0.0
        if min_experience is not None and exp_value < min_experience:
            continue
        if max_experience is not None and exp_value > max_experience:
            continue
        if category and (item.get("category") or "").casefold() != category.casefold():
            continue
        item["secondary_skills"] = secondary
        item["matching_skills"] = matched
        item["all_skills"] = ([primary] if primary else []) + secondary
        results.append(item)

    reverse = sort_order == "desc"
    if sort_by == "experience_years":
        results.sort(key=lambda x: float(x.get("experience_years") or 0), reverse=reverse)
    elif sort_by == "uploaded_at":
        results.sort(key=lambda x: x.get("uploaded_at") or "", reverse=reverse)
    else:
        results.sort(key=lambda x: (x.get("name") or "").casefold(), reverse=reverse)

    total = len(results)
    start = (page - 1) * page_size
    return {
        "items": results[start:start + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
        "categories": sorted({(dict(r).get("category") or "").strip()
                              for r in rows if (dict(r).get("category") or "").strip()},
                             key=str.casefold),
    }


@router.patch("/api/profiles/{resume_id}")
def update_profile(resume_id: int, body: ProfileUpdate):
    c = _conn()
    try:
        _migrate(c)
        if not c.execute("SELECT 1 FROM resumes WHERE id = ?", (resume_id,)).fetchone():
            raise HTTPException(404, "Resume not found")
        for col in ("primary_skill", "secondary_skills", "category"):
            val = getattr(body, col)
            if val is not None:
                c.execute(f"UPDATE resumes SET {col} = ? WHERE id = ?", (val.strip(), resume_id))
        c.execute("UPDATE resumes SET profile_set = 1 WHERE id = ?", (resume_id,))
        c.commit()
    finally:
        c.close()
    return {"updated": resume_id}
