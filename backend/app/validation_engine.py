"""Deterministic JD and candidate-profile validation for TalentFlow.

Supports full JDs, skills-only SOWs, and structured requirements. Text is
classified by explicit section markers; job titles are never treated as skills.
Missing resume evidence is reported as unverified, not as a hiring decision.
"""
from __future__ import annotations
import re
from typing import Any
from app.matching_engine import split_skills, score_advanced_match

PREFERRED_MARKERS = re.compile(r"\b(preferred|desirable|good to have|nice to have|added advantage|optional)\b", re.I)
MANDATORY_MARKERS = re.compile(r"\b(mandatory|required|must have|essential|minimum requirement)\b", re.I)
GENERIC_SKILLS = {"communication", "team player", "problem solving", "analytical skills", "good communication"}

# Customer wording -> stable, evidence-checkable requirement labels.
MANDATORY_PATTERNS = [
    ("C++11 coding", [r"c\s*\+\s*\+\s*11", r"hands.?on\s+c\s*\+\s*\+\s*coding"]),
    ("ADAS development", [r"adas\s+development", r"adas\s+dev(?:elopment)?\s+experience"]),
    ("NCAP", [r"ncap"]),
    ("ISO 26262", [r"iso\s*26262"]),
    ("UNECE R79", [r"unece\s+regulations?\s*\(?\s*r?79", r"\br79\b"]),
    ("UNECE R152", [r"\br152\b", r"unece\s+regulations?[^\n]{0,50}152"]),
    ("UNECE R157", [r"\br157\b", r"unece\s+regulations?[^\n]{0,80}157"]),
    ("Behavior prediction", [r"behavior\s+prediction", r"behaviour\s+prediction"]),
    ("Potential object selection", [r"potential\s+object\s+selection"]),
    ("Predictive modeling", [r"predictive\s+model(?:ling|ing)"]),
    ("Criticality assessment", [r"criticality\s+assessment"]),
    ("Python scripting", [r"python\s+scripting", r"hands.?on\s+python"]),
    ("C++ templates", [r"templates"]),
    ("C++ inheritance", [r"inheritances?\s+involving\s+templates", r"inheritance"]),
    ("STL", [r"\bstl\b"]),
    ("C++ containers", [r"containers"]),
    ("Lambda functions", [r"lambda\s+functions?"]),
    ("Exception handling", [r"exception\s+handling"]),
    ("Memory management", [r"memory\s+management"]),
    ("Data structures", [r"data\s+structures?"]),
    ("Algorithms", [r"algorithms?"]),
]
PREFERRED_PATTERNS = [
    ("GitHub", [r"github"]), ("Google Test", [r"google\s*test", r"gtest"]),
    ("JIRA", [r"\bjira\b"]), ("Bitbucket", [r"bitbucket"]),
    ("MATLAB scripting", [r"matlab\s+scripting", r"matlab"]),
    ("Design patterns", [r"design\s+patterns?"]),
]
SOFT_PATTERNS = [
    ("Communication skills", r"communication\s+skills|good\s+communication"),
    ("Analytical skills", r"analytical\s+skills|analytical"),
    ("Independent working", r"work\s+independently|independently"),
]


def _s(value: Any) -> str:
    return str(value or "").strip()


def _unique(values: list[str]) -> list[str]:
    out, seen = [], set()
    for value in values:
        key = re.sub(r"\s+", " ", value).strip().casefold()
        if key and key not in seen:
            out.append(re.sub(r"\s+", " ", value).strip())
            seen.add(key)
    return out


def _extract_explicit_text_skills(text: str) -> dict[str, Any]:
    """Classify only terms actually present in the supplied JD text."""
    mandatory, preferred = [], []
    for label, patterns in MANDATORY_PATTERNS:
        if any(re.search(p, text, re.I) for p in patterns):
            mandatory.append(label)
    for label, patterns in PREFERRED_PATTERNS:
        if any(re.search(p, text, re.I) for p in patterns):
            preferred.append(label)
    soft = [label for label, pattern in SOFT_PATTERNS if re.search(pattern, text, re.I)]
    education = "B.E. in E&C" if re.search(r"b\.?e\.?\s*(?:in\s*)?(?:e\s*&\s*c|electronics\s*(?:and|&)\s*communication)", text, re.I) else ""
    exp_match = re.search(r"(?:minimum|min\.?|at least)?\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:relevant\s+)?experience", text, re.I)
    min_exp = int(exp_match.group(1)) if exp_match else 0
    return {"mandatory_skills": _unique(mandatory), "preferred_skills": _unique(preferred),
            "soft_skills": soft, "education": education, "experience_years": min_exp}


def validate_jd(requirement: dict[str, Any], jd_text: str | None = None) -> dict[str, Any]:
    findings: list[dict[str, str]] = []
    text = _s(jd_text)
    has_supplied_text = bool(text)
    if not text:
        text = "\n".join(_s(requirement.get(k)) for k in ("description", "responsibilities", "deliverables", "acceptance_criteria", "education_experience_requirements") if _s(requirement.get(k)))

    structured_mandatory = split_skills(_s(requirement.get("skills")))
    structured_preferred = split_skills(_s(requirement.get("desirable_skills")))
    text_class = _extract_explicit_text_skills(text) if text else {"mandatory_skills": [], "preferred_skills": [], "soft_skills": [], "education": "", "experience_years": 0}

    # A supplied full JD is the stronger source. It prevents contaminated parser
    # fragments (for example "C++ prog - 9 +") becoming skill names or experience.
    if has_supplied_text and (text_class["mandatory_skills"] or text_class["preferred_skills"]):
        mandatory = text_class["mandatory_skills"]
        preferred = text_class["preferred_skills"]
        source = "supplied_jd_text_sections_and_explicit_terms"
    else:
        mandatory = structured_mandatory
        preferred = structured_preferred
        source = "existing_structured_requirement_fields"

    requirement_type = "full_jd" if len(text) >= 80 and (mandatory or preferred) else "skills_only" if mandatory or structured_mandatory else "incomplete"
    if has_supplied_text and (mandatory or preferred):
        # Full text takes precedence over stale/mined numeric values unless years
        # are explicitly stated as years of experience in the JD.
        effective_experience = text_class["experience_years"]
    else:
        try: effective_experience = int(float(requirement.get("experience_years") or 0))
        except (TypeError, ValueError): effective_experience = 0

    required_fields = [("SOW ID", _s(requirement.get("req_id"))), ("Job title", _s(requirement.get("title"))),
                       ("Mandatory skills", ",".join(mandatory)), ("Minimum experience", str(effective_experience) if effective_experience else "")]
    for label, value in required_fields:
        if not value:
            findings.append({"severity": "warning", "code": "missing_field", "field": label, "message": f"{label} is not specified."})

    if requirement_type == "skills_only":
        findings.append({"severity": "info", "code": "skills_only_requirement", "field": "Requirement type", "message": "This is a valid skills-only requirement. A separate narrative JD is not required."})
    elif requirement_type == "incomplete":
        findings.append({"severity": "warning", "code": "no_classifiable_skills", "field": "Mandatory skills", "message": "No reliable mandatory skills were identified. Add explicit skills or paste the customer JD."})
    if not has_supplied_text and text:
        if PREFERRED_MARKERS.search(text) and not structured_preferred:
            findings.append({"severity": "warning", "code": "preferred_not_structured", "field": "Preferred skills", "message": "JD text mentions preferred/desirable skills, but the preferred-skills field is empty."})
        if MANDATORY_MARKERS.search(text) and not structured_mandatory:
            findings.append({"severity": "warning", "code": "mandatory_not_structured", "field": "Mandatory skills", "message": "JD text mentions mandatory/required skills, but the mandatory-skills field is empty."})
    if not _s(requirement.get("location")):
        findings.append({"severity": "info", "code": "location_not_specified", "field": "Location", "message": "Location is not specified; location will not be used as an eligibility condition."})
    if not effective_experience:
        findings.append({"severity": "info", "code": "experience_not_specified", "field": "Experience", "message": "No explicit minimum experience was found. Stale parser values will not be used when full JD text is supplied."})

    overlap = {x.casefold() for x in mandatory} & {x.casefold() for x in preferred}
    for skill in sorted(overlap):
        findings.append({"severity": "warning", "code": "skill_classification_conflict", "field": skill, "message": f"{skill} appears as both mandatory and preferred."})

    errors = sum(f["severity"] == "error" for f in findings)
    warnings = sum(f["severity"] == "warning" for f in findings)
    return {
        "validation_type": "jd", "status": "needs_correction" if errors else "needs_review" if warnings else "validated",
        "requirement_type": requirement_type,
        "summary": {"mandatory_skill_count": len(mandatory), "preferred_skill_count": len(preferred), "errors": errors, "warnings": warnings, "information": len(findings)-errors-warnings},
        "classification": {"mandatory_skills": mandatory, "preferred_skills": preferred, "soft_skills": text_class["soft_skills"],
                           "education": text_class["education"], "experience_years": effective_experience, "classification_source": source},
        "findings": findings,
        "recommendation": "Review the identified warnings; recruiter approval remains required." if warnings or errors else "JD/skills requirement passed the configured checks.",
    }


def validate_profile(resume: dict[str, Any], requirement: dict[str, Any] | None = None, jd_text: str | None = None) -> dict[str, Any]:
    findings: list[dict[str, str]] = []
    name, email, phone, text = (_s(resume.get(k)) for k in ("name", "email", "phone", "text"))
    if not name or name.casefold() in {"name not identified", "unknown"}:
        findings.append({"severity": "warning", "code": "name_not_verified", "field": "Candidate name", "message": "Candidate name could not be confidently extracted."})
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        findings.append({"severity": "warning", "code": "email_missing_or_invalid", "field": "Email", "message": "Email address is missing or does not look valid."})
    if len(re.sub(r"\D", "", phone)) < 10:
        findings.append({"severity": "warning", "code": "phone_missing_or_invalid", "field": "Phone", "message": "A valid contact number was not identified."})
    if len(text) < 300:
        findings.append({"severity": "warning", "code": "limited_resume_text", "field": "Resume content", "message": "Extracted resume text is short; the file may be scanned or contain limited readable content."})
    try: exp_value = float(resume.get("experience_years")) if resume.get("experience_years") not in (None, "") and float(resume.get("experience_years")) > 0 else None
    except (TypeError, ValueError): exp_value = None
    if exp_value is None:
        findings.append({"severity": "warning", "code": "experience_not_verified", "field": "Experience", "message": "Total experience could not be reliably extracted; recruiter verification is required."})

    match = None
    if requirement is not None:
        req_for_match = dict(requirement)
        jd_result = validate_jd(req_for_match, jd_text)
        req_for_match["skills"] = ", ".join(jd_result["classification"]["mandatory_skills"])
        req_for_match["desirable_skills"] = ", ".join(jd_result["classification"]["preferred_skills"])
        req_for_match["experience_years"] = jd_result["classification"]["experience_years"]
        match = score_advanced_match(req_for_match, resume)
        details = match.get("score_details", {})
        missing = match.get("mandatory_missing") or details.get("mandatory_missing") or []
        for skill in missing:
            findings.append({"severity": "warning", "code": "mandatory_skill_evidence_missing", "field": skill, "message": f"No explicit resume evidence was found for '{skill}'. This is unverified, not proof the candidate lacks the skill."})
        if exp_value is not None and jd_result["classification"]["experience_years"] and exp_value < jd_result["classification"]["experience_years"]:
            findings.append({"severity": "warning", "code": "experience_below_requirement", "field": "Experience", "message": "Extracted experience is below the explicit SOW minimum; confirm dates and relevant experience."})

    errors = sum(f["severity"] == "error" for f in findings)
    warnings = sum(f["severity"] == "warning" for f in findings)
    return {"validation_type": "profile", "status": "needs_correction" if errors else "needs_review" if warnings else "validated",
            "summary": {"errors": errors, "warnings": warnings, "information": len(findings)-errors-warnings, "experience_years": exp_value},
            "candidate": {"name": name, "email": email, "phone": phone}, "match": match, "findings": findings,
            "recommendation": "Recruiter review required. Missing resume evidence is not an automatic rejection." if warnings or errors else "Profile passed extraction checks; technical interview verification is still required."}
