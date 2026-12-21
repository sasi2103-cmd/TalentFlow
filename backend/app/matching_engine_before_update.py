"""Explainable hybrid matching engine for TalentFlow.

Scores only criteria that are actually specified in the requirement. Unspecified
criteria are excluded and the remaining weights are normalized to 100%.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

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

BASE_WEIGHTS = {
    "mandatory_skills": 40,
    "desirable_skills": 15,
    "experience": 15,
    "domain_evidence": 15,
    "location": 10,
    "education": 5,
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
    return re.compile(r"(?<![\w])" + re.escape(variant) + r"(?![\w])", re.I)


@lru_cache(maxsize=256)
def _prepared(text: str) -> tuple[tuple[str, ...], str]:
    lines = tuple(re.sub(r"\s+", " ", line).strip(" •\t-") for line in text.splitlines())
    return lines, text.casefold()


def _find_evidence(skill: str, text: str) -> str | None:
    lines, folded = _prepared(text)
    for variant in _variants(skill):
        if variant.casefold() not in folded:
            continue
        pattern = _pattern(variant)
        for line in lines:
            if line and pattern.search(line):
                return line[:240]
    return None


@lru_cache(maxsize=1024)
def _tokens(source: str) -> frozenset[str]:
    return frozenset(
        token for token in re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]{2,}", source.casefold())
        if token not in STOP_WORDS
    )


@lru_cache(maxsize=8192)
def _token_pattern(token: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + re.escape(token) + r"(?!\w)")


def _domain_score(req: Any, resume_text: str) -> tuple[float, list[str], bool]:
    source = f"{req['title'] or ''} {req['description'] or ''}"
    tokens = _tokens(source)
    if not tokens:
        return 0.0, [], False
    resume = _prepared(resume_text)[1]
    matched = sorted(
        token for token in tokens
        if token in resume and _token_pattern(token).search(resume)
    )
    return round(len(matched) / len(tokens) * 100, 1), matched[:12], True


def _has_key(row: Any, key: str) -> bool:
    try:
        return key in row.keys()
    except (AttributeError, TypeError):
        return isinstance(row, dict) and key in row


def _value(row: Any, key: str, default: Any = None) -> Any:
    return row[key] if _has_key(row, key) else default


def score_advanced_match(req: Any, resume: Any) -> dict[str, Any]:
    """Return a normalized score, mandatory eligibility and evidence details."""
    text = _value(resume, "text", "") or ""
    mandatory = split_skills(_value(req, "skills", "") or "")
    desirable = split_skills(_value(req, "desirable_skills", "") or "")

    mandatory_evidence = [{"skill": skill, "evidence": _find_evidence(skill, text)} for skill in mandatory]
    desirable_evidence = [{"skill": skill, "evidence": _find_evidence(skill, text)} for skill in desirable]
    matched = [item["skill"] for item in mandatory_evidence if item["evidence"]]
    missing = [item["skill"] for item in mandatory_evidence if not item["evidence"]]
    desirable_matched = [item["skill"] for item in desirable_evidence if item["evidence"]]
    desirable_missing = [item["skill"] for item in desirable_evidence if not item["evidence"]]

    mandatory_score = (len(matched) / len(mandatory) * 100) if mandatory else 0.0
    desirable_score = (len(desirable_matched) / len(desirable) * 100) if desirable else 0.0

    min_exp = max(int(_value(req, "experience_years", 0) or 0), 0)
    max_exp = max(int(_value(req, "max_experience_years", 0) or 0), 0)
    years = max(float(_value(resume, "experience_years", 0) or 0), 0.0)
    experience_applicable = min_exp > 0 or max_exp > 0
    exp_score = 100.0
    if min_exp > 0:
        exp_score = min(years / min_exp, 1.0) * 100
    if max_exp > 0 and years > max_exp:
        exp_score = max(65.0, exp_score - min((years - max_exp) * 5, 25))

    location = str(_value(req, "location", "") or "").strip()
    location_found = bool(
        location and re.search(r"(?<!\w)" + re.escape(location) + r"(?!\w)", text, re.I)
    )
    location_applicable = bool(location)
    location_score = 100.0 if location_found else 50.0

    education_req = str(_value(req, "education", "") or "").strip()
    education_found = bool(education_req and education_req.casefold() in text.casefold())
    education_applicable = bool(education_req)
    education_score = 100.0 if education_found else 50.0

    domain_score, domain_terms, domain_applicable = _domain_score(req, text)

    factor_scores: dict[str, float] = {}
    if mandatory:
        factor_scores["mandatory_skills"] = round(mandatory_score, 1)
    if desirable:
        factor_scores["desirable_skills"] = round(desirable_score, 1)
    if experience_applicable:
        factor_scores["experience"] = round(exp_score, 1)
    if domain_applicable:
        factor_scores["domain_evidence"] = round(domain_score, 1)
    if location_applicable:
        factor_scores["location"] = round(location_score, 1)
    if education_applicable:
        factor_scores["education"] = round(education_score, 1)

    applicable_weights = {name: BASE_WEIGHTS[name] for name in factor_scores}
    weight_total = sum(applicable_weights.values())
    effective_weights = {
        name: round(weight / weight_total * 100, 2)
        for name, weight in applicable_weights.items()
    } if weight_total else {}
    total = (
        sum(factor_scores[name] * applicable_weights[name] for name in factor_scores) / weight_total
        if weight_total else 0.0
    )

    must_have_pass = not missing
    if not mandatory or must_have_pass:
        eligibility_status = "eligible"
    elif matched:
        eligibility_status = "review"
    else:
        eligibility_status = "not_eligible"

    recommendations: list[str] = []
    if missing:
        recommendations.append("Review mandatory skill gaps before shortlisting.")
    if max_exp and years > max_exp:
        recommendations.append("Candidate experience is above the requested range; confirm level and budget.")
    if location_applicable and not location_found:
        recommendations.append("Confirm candidate location or willingness to relocate.")
    if education_applicable and not education_found:
        recommendations.append("Verify the candidate's education against the requirement.")
    if not recommendations:
        recommendations.append("Review project evidence and validate skills in the technical interview.")

    return {
        "score": round(total, 1),
        "skill_score": round(mandatory_score, 1),
        "exp_score": round(exp_score, 1) if experience_applicable else 0.0,
        "loc_score": round(location_score, 1) if location_applicable else 0.0,
        "matched": matched,
        "missing": missing,
        "desirable_matched": desirable_matched,
        "desirable_missing": desirable_missing,
        "must_have_pass": must_have_pass,
        "eligibility_status": eligibility_status,
        "mandatory_match_ratio": round(mandatory_score, 1),
        "base_weights": BASE_WEIGHTS.copy(),
        "weights": effective_weights,
        "applicable_factors": list(factor_scores.keys()),
        "factor_scores": factor_scores,
        "skill_evidence": mandatory_evidence + desirable_evidence,
        "domain_terms_found": domain_terms,
        "recommendations": recommendations,
        "location_found": location_found,
        "education_found": education_found,
    }
