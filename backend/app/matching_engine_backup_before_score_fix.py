"""Explainable hybrid matching engine for TalentFlow.

This first advanced version combines deterministic skill taxonomy matching,
resume evidence extraction and configurable weighted scoring. It is deliberately
transparent; an embedding/LLM provider can be added later behind this interface.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

# Canonical skill -> common resume/JD variants. Extend this taxonomy as recruiters
# add technologies. Matching is case-insensitive and uses word boundaries.
SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "AUTOSAR": ("autosar", "auto sar"),
    "AUTOSAR BSW": ("autosar bsw", "basic software", "bsw module", "bsw development"),
    "RTE": ("rte", "runtime environment", "run time environment"),
    "CAN": ("can protocol", "controller area network", "can bus"),
    "CAN FD": ("can fd", "can-fd", "can flexible data rate"),
    "LIN": ("lin bus", "local interconnect network", "lin protocol"),
    "UDS": ("uds", "unified diagnostic services", "iso 14229"),
    "DoIP": ("doip", "diagnostics over internet protocol", "iso 13400"),
    "J1939": ("j1939", "sae j1939"),
    "CAPL": ("capl", "communication access programming language"),
    "CANoe": ("canoe", "vector canoe"),
    "CANalyzer": ("canalyzer", "vector canalyzer"),
    "HIL Testing": ("hil testing", "hardware in the loop", "hardware-in-the-loop", "hil validation"),
    "SIL Testing": ("sil testing", "software in the loop", "software-in-the-loop", "sil validation"),
    "dSPACE": ("dspace", "control desk", "controldesk", "automation desk", "automationdesk"),
    "Python": ("python",),
    "Embedded C": ("embedded c", "embedded-c", "firmware c"),
    "C++": ("c++", "cpp", "cplusplus"),
    "Linux": ("linux", "embedded linux"),
    "Yocto": ("yocto", "yocto project", "openembedded"),
    "FreeRTOS": ("freertos", "free rtos"),
    "QNX": ("qnx", "qnx neutrino"),
    "Jenkins": ("jenkins",),
    "GitLab CI": ("gitlab ci", "gitlab ci/cd", "gitlab pipeline"),
    "Docker": ("docker", "containerization"),
    "Kubernetes": ("kubernetes", "k8s"),
    "REST API": ("rest api", "restful api", "rest services"),
    "SQL": ("sql", "structured query language"),
    "PostgreSQL": ("postgresql", "postgres"),
    "Playwright": ("playwright",),
    "Selenium": ("selenium",),
    "Robot Framework": ("robot framework", "robotframework"),
    "ISTQB": ("istqb",),
    "AUTOMOTIVE SPICE": ("automotive spice", "aspice", "a-spice"),
    "ISO 26262": ("iso 26262", "functional safety"),
}

STOP_WORDS = {
    "and", "or", "the", "with", "for", "in", "of", "to", "a", "an",
    "engineer", "developer", "experience", "knowledge", "good", "strong",
    "working", "work", "years", "year", "skill", "skills", "required",
    "must", "have", "should", "preferred", "responsibility", "responsibilities",
}


def split_skills(value: str | None) -> list[str]:
    return list(dict.fromkeys(s.strip() for s in re.split(r"[,;|\n]+", value or "") if s.strip()))


@lru_cache(maxsize=4096)
def _variants(skill: str) -> tuple[str, ...]:
    canonical = skill.strip().casefold()
    for key, aliases in SKILL_ALIASES.items():
        if canonical == key.casefold() or canonical in {a.casefold() for a in aliases}:
            return tuple(dict.fromkeys((key, *aliases)))
    return (skill.strip(),)


@lru_cache(maxsize=4096)
def _pattern(variant: str) -> re.Pattern:
    # Short acronyms also use boundaries to avoid e.g. CAN matching "candidates".
    return re.compile(r"(?<![\w])" + re.escape(variant) + r"(?![\w])", re.I)


@lru_cache(maxsize=256)
def _prepared(text: str) -> tuple[tuple[str, ...], str]:
    """Cleaned lines and the case-folded text of one resume, computed once and reused for every skill."""
    lines = tuple(re.sub(r"\s+", " ", line).strip(" •\t-") for line in text.splitlines())
    return lines, text.casefold()


def _find_evidence(skill: str, text: str) -> str | None:
    lines, folded = _prepared(text)
    for variant in _variants(skill):
        if variant.casefold() not in folded:  # cheap check first: most skills are simply absent
            continue
        pattern = _pattern(variant)
        for line in lines:
            if line and pattern.search(line):
                return line[:240]
    return None


@lru_cache(maxsize=1024)
def _tokens(source: str) -> frozenset[str]:
    return frozenset(t for t in re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]{2,}", source.casefold()) if t not in STOP_WORDS)


@lru_cache(maxsize=8192)
def _token_pattern(token: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + re.escape(token) + r"(?!\w)")


def _domain_score(req: Any, resume_text: str) -> tuple[float, list[str]]:
    source = f"{req['title'] or ''} {req['description'] or ''}"
    tokens = _tokens(source)
    if not tokens:
        return 100.0, []
    resume = _prepared(resume_text)[1]
    matched = sorted(t for t in tokens if t in resume and _token_pattern(t).search(resume))
    return round(len(matched) / len(tokens) * 100, 1), matched[:12]


def score_advanced_match(req: Any, resume: Any) -> dict[str, Any]:
    """Return overall score, component scores, skill evidence and recruiter guidance."""
    text = resume["text"] or ""
    mandatory = split_skills(req["skills"])
    desirable = split_skills(req["desirable_skills"] if "desirable_skills" in req.keys() else "")

    mandatory_evidence = [{"skill": s, "evidence": _find_evidence(s, text)} for s in mandatory]
    desirable_evidence = [{"skill": s, "evidence": _find_evidence(s, text)} for s in desirable]
    matched = [x["skill"] for x in mandatory_evidence if x["evidence"]]
    missing = [x["skill"] for x in mandatory_evidence if not x["evidence"]]
    desirable_matched = [x["skill"] for x in desirable_evidence if x["evidence"]]

    mandatory_score = len(matched) / len(mandatory) * 100 if mandatory else 100.0
    desirable_score = len(desirable_matched) / len(desirable) * 100 if desirable else 100.0
    min_exp = max(int(req["experience_years"] or 0), 0)
    max_exp = int(req["max_experience_years"] or 0) if "max_experience_years" in req.keys() else 0
    years = float(resume["experience_years"] or 0)
    if min_exp == 0:
        exp_score = 100.0
    else:
        exp_score = min(years / min_exp, 1.0) * 100
    if max_exp and years > max_exp:
        exp_score = max(65.0, exp_score - min((years - max_exp) * 5, 25))

    location = (req["location"] or "").strip()
    location_found = bool(location and re.search(r"(?<!\w)" + re.escape(location) + r"(?!\w)", text, re.I))
    location_score = 100.0 if not location else (100.0 if location_found else 50.0)

    education_req = (req["education"] or "").strip() if "education" in req.keys() else ""
    education_found = bool(education_req and education_req.casefold() in text.casefold())
    education_score = 100.0 if not education_req else (100.0 if education_found else 50.0)

    domain_score, domain_terms = _domain_score(req, text)
    # Weights are deliberately visible and returned to the UI for score explanation.
    weights = {"mandatory_skills": 40, "desirable_skills": 15, "experience": 15,
               "domain_evidence": 15, "location": 10, "education": 5}
    total = (
        mandatory_score * .40 + desirable_score * .15 + exp_score * .15
        + domain_score * .15 + location_score * .10 + education_score * .05
    )
    must_have_pass = not missing
    recommendations = []
    if missing:
        recommendations.append("Review mandatory skill gaps before shortlisting.")
    if max_exp and years > max_exp:
        recommendations.append("Candidate experience is above the requested range; confirm level and budget.")
    if location and not location_found:
        recommendations.append("Confirm candidate location or willingness to relocate.")
    if not recommendations:
        recommendations.append("Review project evidence and validate skills in the technical interview.")

    return {
        "score": round(total, 1),
        "skill_score": round(mandatory_score, 1),
        "exp_score": round(exp_score, 1),
        "loc_score": round(location_score, 1),
        "matched": matched,
        "missing": missing,
        "desirable_matched": desirable_matched,
        "desirable_missing": [x["skill"] for x in desirable_evidence if not x["evidence"]],
        "must_have_pass": must_have_pass,
        "weights": weights,
        "factor_scores": {
            "mandatory_skills": round(mandatory_score, 1),
            "desirable_skills": round(desirable_score, 1),
            "experience": round(exp_score, 1),
            "domain_evidence": round(domain_score, 1),
            "location": round(location_score, 1),
            "education": round(education_score, 1),
        },
        "skill_evidence": mandatory_evidence + desirable_evidence,
        "domain_terms_found": domain_terms,
        "recommendations": recommendations,
        "location_found": location_found,
        "education_found": education_found,
    }
