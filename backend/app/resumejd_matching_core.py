"""Role-agnostic matching and sourcing-query helpers for the recruitment workspace.

This is a transparent keyword/evidence scorer, not a hiring decision engine. It
keeps each component score and the matched/missing evidence visible for review.
"""
from __future__ import annotations
from app.priority_labels import normalize_priority_labels
import hashlib
import json
import re
from functools import lru_cache
from typing import Any


SYNONYMS = {
    "c++": ["cpp", "c plus plus", "c/c++"],
    "cpp": ["c++", "c plus plus"],
    "c#": ["c sharp", "csharp"],
    ".net": ["dotnet", "net framework", "asp.net"],
    "asp.net core": ["aspnet core", "asp.net"],
    "javascript": ["js", "ecmascript"],
    "typescript": ["ts"],
    "kubernetes": ["k8s"],
    "amazon web services": ["aws"],
    "azure devops": ["ado"],
    "ci/cd": ["continuous integration", "continuous delivery", "continuous deployment"],
    "can fd": ["canfd", "can flexible data rate"],
    "uds": ["iso 14229", "unified diagnostic services"],
    "hil": ["hardware in the loop", "hardware-in-the-loop"],
    "sil": ["software in the loop", "software-in-the-loop"],
    "autosar": ["autosar classic", "autosar adaptive"],
    "device driver development": ["device drivers", "linux device drivers", "driver development", "device driver", "kernel driver"],
    "device driver": ["device drivers", "linux device driver", "kernel driver", "kernel drivers", "driver development", "drivers"],
    "bengaluru": ["bangalore"],
    "bangalore": ["bengaluru"],
    "bsp development": ["linux bsp", "board support package", "bsp"],
    "arm/arm64 architecture": ["arm", "arm64", "aarch64"],
    "board bring-up": ["board bring up", "platform bring-up", "platform bring up"],
    "soc bring-up": ["soc bring up", "soc bring-up", "board bring up"],
    "yocto/bitbake": ["yocto", "bitbake"],
    "cross-compilation": ["cross compilation", "cross-compiler", "cross compiler", "cross-compilation toolchain"],
    "linux kernel": ["linux kernel modules"],
    "linux kernel debugging": ["kernel debugging", "kernel logs", "dmesg"],
    "linux debugging tools": ["dmesg", "gdb", "trace32", "kernel logs"],
    "arm64": ["aarch64", "arm 64", "arm64 architecture"],
    "low-level debugging": ["low level debugging", "system-level debugging", "system level debugging"],
}
# Additional canonical aliases retained from TalentFlow's original matching engine.
# These are merged with ResumeJDMatching synonyms; ambiguous short tokens are intentionally
# represented by qualified phrases (for example "CAN protocol", not bare "CAN").
SYNONYMS.update({
    "autosar bsw": ["basic software", "bsw module", "bsw development", "autosar basic software"],
    "rte": ["runtime environment", "run time environment"],
    "can": ["can protocol", "controller area network", "can bus"],
    "can fd": ["canfd", "can flexible data rate", "can-fd"],
    "lin": ["lin bus", "local interconnect network", "lin protocol"],
    "doip": ["diagnostics over internet protocol", "iso 13400"],
    "j1939": ["sae j1939"],
    "capl": ["communication access programming language"],
    "canoe": ["vector canoe"],
    "canalyzer": ["vector canalyzer", "can analyser"],
    "dspace": ["control desk", "controldesk", "automation desk", "automationdesk"],
    "embedded c": ["embedded-c", "firmware c"],
    "yocto": ["yocto project", "openembedded"],
    "freertos": ["free rtos"],
    "qnx": ["qnx neutrino"],
    "gitlab ci": ["gitlab ci/cd", "gitlab pipeline"],
    "rest api": ["restful api", "rest services"],
    "robot framework": ["robotframework"],
    "automotive spice": ["aspice", "a-spice"],
    "iso 26262": ["functional safety"],
    "hil": ["hil testing", "hil validation", "hardware in the loop", "hardware-in-the-loop"],
    "sil": ["sil testing", "sil validation", "software in the loop", "software-in-the-loop"],
    "bootloader": ["boot loader", "firmware update", "firmware flashing"],
    "stm32": ["stm32h7", "stm32f"],
    "nrf52": ["nrf52833", "nrf52840", "nrf52 series"],
    "c++11 coding": ["c++11", "hands-on c++ coding", "cpp11"],
    "adas development": ["adas", "adas development experience", "advanced driver assistance systems"],
    "unece r79": ["r79", "unece regulation 79"],
    "unece r152": ["r152", "unece regulation 152"],
    "unece r157": ["r157", "unece regulation 157"],
    "behavior prediction": ["behaviour prediction"],
    "predictive modeling": ["predictive modelling"],
    "potential object selection": ["potential-object selection"],
    "c++ templates": ["templates", "cpp templates"],
    "c++ inheritance": ["inheritance involving templates", "template inheritance"],
    "c++ containers": ["containers"],
    "lambda functions": ["lambda function"],
    "python scripting": ["python", "hands-on python scripting"],
    "google test": ["gtest", "googletest", "google tests"],
    "matlab scripting": ["matlab"],
})

STOP_WORDS = set("the and for with from that this into using use used have has had are was were will would should can may not all any their they them you your our role job work working experience years year strong good knowledge skills skill understanding proven hands on hands-on ability requirements requirement required preferred advantage plus responsible responsibility responsibilities candidate candidates engineer engineering developer development team teams tools tool systems system software application applications project projects customer services service including such related across support develop maintain design test testing execute perform ensure provide collaborate implement create good excellent solid relevant other its as at by of in on to a an is be it or we if etc experience description title must preferred desirable various different multiple both any candidate overall minimum maximum bachelor degree equivalent education qualifications qualification".split())


def _norm(text: Any) -> str:
    value = str(text or "").casefold()
    substitutions = [
        (r"c\s*\+\s*\+", " cpp "), (r"c\s*#", " csharp "),
        (r"\.\s*net", " dotnet "), (r"asp\s*\.\s*net", " aspnet "),
        (r"node\s*\.\s*js", " nodejs "), (r"ci\s*/\s*cd", " cicd "),
        (r"can\s*/\s*can\s*fd", " can canfd "),
    ]
    for pattern, repl in substitutions:
        value = re.sub(pattern, repl, value)
    value = value.replace("_", " ").replace("-", " ").replace("/", " ")
    value = re.sub(r"[^a-z0-9+#.\s]", " ", value)
    # A period belongs to a token only when it sits between alphanumerics (vue.js, v2.1).
    # Sentence-final / leading periods must not glue to the neighbouring word, otherwise
    # "...experience with Python." would never match the skill "Python".
    value = re.sub(r"\.(?![a-z0-9])", " ", value)
    value = re.sub(r"(?<![a-z0-9+#])\.", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


@lru_cache(maxsize=4096)
def _normalized_variants(term: str) -> tuple[str, ...]:
    original = str(term or "").strip()
    if not original:
        return ()
    key = original.casefold()
    variants = [original, *SYNONYMS.get(key, [])]
    for canonical, aliases in SYNONYMS.items():
        if key in {str(alias).casefold() for alias in aliases}:
            variants.extend([canonical, *aliases])
    result = []
    for variant in variants:
        normalized = _norm(variant)
        if normalized and normalized not in result:
            result.append(normalized)
    return tuple(result)


def _term_matches_normalized(term: str, normalized_candidate: str) -> bool:
    # Exact phrase boundaries avoid false positives such as C matching "C++" or "React" matching "React Native" only accidentally.
    for variant in _normalized_variants(str(term or "")):
        if f" {variant} " in normalized_candidate:
            return True
    return False


def _term_matches(term: str, candidate_text: str) -> bool:
    return _term_matches_normalized(term, f" {_norm(candidate_text)} ")


def _unique(items: list[Any]) -> list[str]:
    out, seen = [], set()
    for item in items:
        s = re.sub(r"\s+", " ", str(item or "")).strip(" \t\r\n-*•")
        if not s or len(s) > 120:
            continue
        key = s.casefold()
        if key not in seen:
            out.append(s)
            seen.add(key)
    return out


def _list(data: dict[str, Any], *keys: str) -> list[str]:
    result = []
    for key in keys:
        value = data.get(key)
        if isinstance(value, list):
            result.extend(value)
        elif isinstance(value, str):
            result.extend(re.split(r"[\n,;|]+", value))
    return _unique(result)


def experience_range(value: Any) -> tuple[float | None, float | None]:
    text = str(value or "").strip()
    match = re.search(r"(?<!\d)(\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:\.\d+)?)(?:\s*\+)?\s*(?:years?|yrs?)?\b", text, re.I)
    if match:
        low, high = float(match.group(1)), float(match.group(2))
        return (low, high) if high >= low else (None, None)
    match = re.search(r"(?<!\d)(\d+(?:\.\d+)?)\s*\+\s*(?:years?|yrs?)?\b", text, re.I)
    if match:
        return float(match.group(1)), None
    match = re.search(r"(?<!\d)(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\b", text, re.I)
    if match:
        return float(match.group(1)), None
    return None, None


def parse_candidate_experience(text: str, supplied: Any = None) -> tuple[float | None, str]:
    if supplied not in (None, ""):
        low, high = experience_range(supplied)
        if low is not None:
            val = (low + high) / 2 if high is not None else low
            return val, f"Source value '{supplied}'" + (" (midpoint estimate of range)" if high is not None else "")

    source = str(text or "")
    # Prefer explicitly labelled totals before a domain-specific duration.
    patterns = [
        (r"(?:total|overall|professional|work)\s+experience\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)", "Explicit total/overall experience statement"),
        (r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:overall|professional|total|work)\s+experience", "Explicit total/overall experience statement"),
        # Common resume summaries: "5+ years of experience in embedded software",
        # "15+ years of experience in R&D", or "11 years of software development experience".
        (r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+of\s+experience\b", "Resume summary experience statement"),
        (r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?[a-zA-Z/&+ -]{2,70}?\s+experience\b", "Resume summary experience statement"),
        (r"experience\s*[:\-]\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)", "Explicit experience label"),
        (r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:overall|professional|total)\s+experience", "Explicit total/overall experience statement"),
    ]
    for pattern, basis in patterns:
        match = re.search(pattern, source, re.I)
        if match:
            return float(match.group(1)), basis
    return None, "Not extracted; recruiter review needed"


def requirement_skill_terms(analysis: dict[str, Any], customer_skills_text: str = "") -> list[str]:
    """Build a compact scoring list without double-counting every skill mention.

    Explicit requirements and a customer-provided skills column lead. If the JD
    lacks enough explicit skills, supplement from full-JD detected skills up to a
    bounded term count. This avoids one very long JD producing dozens of weakly
    relevant tokens that distort the percentage score.
    """
    primary: list[str] = []
    primary.extend(_list(analysis, "mandatory_skills"))
    primary.extend(re.split(r"[,;|\n]+", customer_skills_text or ""))
    primary.extend(_list(analysis, "customer_provided_skills"))
    primary = [x for x in _unique(primary) if x.casefold() not in {"not identified", "not specified", "none", "n/a", "unknown"}]

    # The full-JD detector supplements short or sparse primary lists, but does not
    # append 20-30 loosely weighted terms when a clear requirement list exists.
    terms = list(primary)
    if len(terms) < 8:
        supplemental: list[str] = []
        supplemental.extend(_list(analysis, "skills_detected_in_full_jd"))
        tools_value = analysis.get("tools")
        if isinstance(tools_value, str) and tools_value.casefold() not in {"not identified", "not specified"}:
            supplemental.extend(re.split(r"[,;|\n]+", tools_value))
        for item in _unique(supplemental):
            if item.casefold() in {x.casefold() for x in terms}:
                continue
            # Avoid redundant shorter aliases if a more precise phrase is already
            # counted (for example, Embedded Linux subsumes Linux).
            if any(re.search(r"(?<!\w)" + re.escape(item) + r"(?!\w)", existing, re.I) for existing in terms if len(existing) > len(item)):
                continue
            if any(re.search(r"(?<!\w)" + re.escape(existing) + r"(?!\w)", item, re.I) for existing in terms if len(item) > len(existing)):
                terms = [existing for existing in terms if not re.search(r"(?<!\w)" + re.escape(existing) + r"(?!\w)", item, re.I)]
            terms.append(item)
            if len(terms) >= 12:
                break
    if not terms:
        terms = _list(analysis, "optional_skills")[:12]

    # Combine alternate spellings for one requirement so they are not counted as
    # separate missing skills (for example Yocto/BitBake or ARM/ARM64).
    folded = {term.casefold() for term in terms}
    if "yocto/bitbake" in folded:
        terms = [term for term in terms if term.casefold() not in {"yocto", "bitbake"}]
    folded = {term.casefold() for term in terms}
    if "arm" in folded and "arm64" in folded:
        rebuilt = []
        inserted = False
        for term in terms:
            if term.casefold() in {"arm", "arm64"}:
                if not inserted:
                    rebuilt.append("ARM/ARM64 Architecture")
                    inserted = True
            else:
                rebuilt.append(term)
        terms = rebuilt
    folded = {term.casefold() for term in terms}
    if "embedded linux" in folded and "linux" in folded:
        terms = [term for term in terms if term.casefold() != "linux"]
    return [term for term in _unique(terms) if len(term.split()) <= 8 and not re.search(r"[.!?].{20,}", term)]


def requirement_fingerprint(customer: str, project: str, title: str, exp: str, location: str, skills: str, description: str, source_reference: str = "") -> str:
    # Keep identical JDs on different source rows as distinct requirements, while
    # making repeat imports of the same source row idempotent.
    raw = "\n".join([customer.casefold().strip(), project.casefold().strip(), title.casefold().strip(), exp.casefold().strip(), location.casefold().strip(), skills.casefold().strip(), description.casefold().strip(), source_reference.casefold().strip()])
    return hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()


def candidate_fingerprint(name: str, email: str, phone: str, resume_text: str) -> str:
    identity = (email or "").casefold().strip() or re.sub(r"\D", "", phone or "") or (name.casefold().strip() + "|" + _norm(resume_text)[:500])
    return hashlib.sha256(identity.encode("utf-8", errors="replace")).hexdigest()


def _role_terms(analysis: dict[str, Any], title: str, description: str) -> list[str]:
    parts = [title]
    responsibilities = _list(analysis, "responsibilities")
    if responsibilities:
        parts.extend(responsibilities[:10])
    elif description:
        parts.append(description[:3000])
    text = _norm(" ".join(parts))
    tokens = re.findall(r"[a-z][a-z0-9+#.]{2,}", text)
    counts: dict[str, int] = {}
    for token in tokens:
        token = token.strip(".+#")
        if len(token) < 3 or token in STOP_WORDS or token.isdigit():
            continue
        counts[token] = counts.get(token, 0) + 1
    ordered = sorted(counts, key=lambda t: (-counts[t], -len(t), t))
    return ordered[:30]


def _explicit_priority_blocks(description: str) -> tuple[str, str]:
    """Collect only content under explicitly-labelled must-have/preferred sections."""
    must_lines: list[str] = []
    preferred_lines: list[str] = []
    state: str | None = None
    for raw in str(description or "").splitlines():
        line = re.sub(r"\s+", " ", raw).strip(" \t-*•\u2022")
        if not line:
            continue
        low = line.casefold().strip()
        # Section headers are deliberately specific: a generic Skills column does not
        # make its items mandatory unless the JD itself says so.
        if re.match(r"^(?:mandatory|must[ -]?have|required|essential)\s+(?:technical\s+)?skills?\b", low) or re.match(r"^(?:must[ -]?have|mandatory|essential|required)\s+requirements?\b", low):
            state = "must"
            tail = re.split(r"[:–—-]", line, maxsplit=1)
            if len(tail) > 1 and tail[1].strip():
                must_lines.append(tail[1].strip())
            continue
        if re.match(r"^(?:preferred|optional|good to have|nice to have|desirable|bonus)\s+(?:technical\s+)?skills?\b", low) or re.match(r"^(?:preferred|good to have|nice to have|desirable)\s+requirements?\b", low):
            state = "preferred"
            tail = re.split(r"[:–—-]", line, maxsplit=1)
            if len(tail) > 1 and tail[1].strip():
                preferred_lines.append(tail[1].strip())
            continue
        if re.match(r"^(?:good to have skills|preferred qualifications|nice to have skills|desirable skills)\b", low):
            state = "preferred"
            continue
        if re.match(r"^(?:key responsibilities|responsibilities|role overview|job description|description|roles and responsibilities|education|qualifications|experience|technical skills|soft skills|general skills|day.to.day work|role & responsibility)\s*[:\-]?\s*$", low):
            state = None
            continue
        if state == "must":
            must_lines.append(line)
        elif state == "preferred":
            preferred_lines.append(line)
    return "\n".join(must_lines), "\n".join(preferred_lines)


def _labelled_experience_values(description: str) -> list[str]:
    values = []
    for line in str(description or "").splitlines():
        if re.search(r"\b(?:overall|minimum work|relevant|total)?\s*experience\s*[:\-]", line, re.I):
            m = re.search(r"\bexperience\s*[:\-]\s*([^;|,.]{1,70})", line, re.I)
            if m and re.search(r"\d", m.group(1)):
                values.append(m.group(1).strip())
    return _unique(values)[:6]


def prepare_requirement(requirement: Any) -> dict[str, Any]:
    try:
        analysis = json.loads(requirement.analysis_json or "{}")
    except Exception:
        analysis = {}
    analysis = analysis if isinstance(analysis, dict) else {}
    description = requirement.job_description or ""
    role_terms = _role_terms(analysis, requirement.job_title, description)
    all_terms = requirement_skill_terms(analysis, requirement.customer_skills_text or "")
    # A priority is assigned only when the JD explicitly identifies it or the
    # analyzer preserved an explicit mandatory/preferred section. Customer skill
    # tags with no priority remain unclassified rather than silently becoming must-haves.
    must_block, preferred_block = _explicit_priority_blocks(normalize_priority_labels(description))
    mandatory = _list(analysis, "mandatory_skills", "must_have_skills", "required_skills")
    preferred = _list(analysis, "preferred_skills", "optional_skills", "good_to_have_skills", "nice_to_have_skills")
    known_terms = _unique(all_terms + mandatory + preferred + _list(analysis, "skills_detected_in_full_jd"))
    mandatory.extend(term for term in known_terms if must_block and _term_matches(term, must_block))
    preferred.extend(term for term in known_terms if preferred_block and _term_matches(term, preferred_block))
    mandatory = _unique(mandatory)
    preferred = [term for term in _unique(preferred) if term.casefold() not in {x.casefold() for x in mandatory}]
    # Include the explicitly prioritised terms in the full comparison list.
    all_terms = _unique(all_terms + mandatory + preferred)
    secondary_terms = [term for term in all_terms if term.casefold() not in {x.casefold() for x in mandatory}]
    labelled_exp = _labelled_experience_values(description)
    exp_discrepancy = []
    if requirement.experience_text and labelled_exp:
        column_range = experience_range(requirement.experience_text)
        for value in labelled_exp:
            desc_range = experience_range(value)
            if column_range[0] is not None and desc_range[0] is not None and column_range != desc_range:
                exp_discrepancy.append(
                    f"Experience discrepancy: structured field says '{requirement.experience_text}', while the JD description says '{value}'. Confirm with the customer."
                )
                break
    return {
        "analysis": analysis,
        "skill_terms": all_terms,
        "secondary_skill_terms": secondary_terms,
        "mandatory_skill_terms": mandatory,
        "preferred_skill_terms": preferred,
        "priority_explicit": bool(mandatory or preferred),
        "role_terms": role_terms,
        "minimum_experience_years": requirement.minimum_experience_years,
        "maximum_experience_years": requirement.maximum_experience_years,
        "location": _norm(requirement.location or ""),
        "experience_discrepancies": exp_discrepancy,
    }


def prepare_candidate(candidate: Any) -> dict[str, Any]:
    text = " ".join(filter(None, [candidate.current_title, candidate.skills_text, candidate.resume_text]))
    return {
        "text": text,
        "normalized_text": f" {_norm(text)} ",
        "experience_years": candidate.total_experience_years,
        "location": _norm(candidate.location or ""),
        "has_resume_or_skills": bool((candidate.resume_text or "").strip() or (candidate.skills_text or "").strip()),
        "has_resume_text": bool((candidate.resume_text or "").strip()),
    }


def _evidence_for_term(term: str, text: str, max_chars: int = 180) -> str | None:
    """Return a short literal resume excerpt supporting a directly found skill term."""
    source = str(text or "")
    variants = [str(term or ""), *SYNONYMS.get(str(term or "").casefold(), [])]
    for variant in variants:
        if not variant:
            continue
        try:
            match = re.search(re.escape(variant), source, re.I)
        except re.error:
            match = None
        if match:
            lo = max(0, match.start() - 55)
            hi = min(len(source), match.end() + 75)
            snippet = re.sub(r"\s+", " ", source[lo:hi]).strip()
            if len(snippet) > max_chars:
                snippet = snippet[:max_chars - 1].rstrip() + "…"
            return snippet
    return None


def classify_score(overall: float, mandatory_coverage: float | None = None, has_evidence: bool = True) -> str:
    """Keep the text recommendation consistent with the actual ranked score."""
    if not has_evidence:
        return "Insufficient evidence — recruiter review"
    if mandatory_coverage is not None and mandatory_coverage < 50:
        return "Mandatory skills not evidenced — review gaps"
    if overall >= 80 and (mandatory_coverage is None or mandatory_coverage >= 75):
        return "Strong evidence alignment — review"
    if overall >= 65:
        return "Potential fit — verify evidence"
    if overall >= 50:
        return "Partial fit — recruiter review"
    return "Lower alignment — verify gaps"


def apply_score_gates(score: float, score_details: dict[str, Any] | None, critical_gaps: list[str] | None = None) -> float:
    """Apply the same mandatory/eligibility gates to rule-based and hybrid scores."""
    details = score_details if isinstance(score_details, dict) else {}
    components = details.get("component_scores") if isinstance(details.get("component_scores"), dict) else {}
    coverage = components.get("mandatory_coverage")
    value = float(score)
    if coverage is not None and float(coverage) < 50:
        value = min(value, 49.9)
    elif coverage is not None and float(coverage) < 75:
        value = min(value, 69.9)
    gate = str(details.get("eligibility_gate_applied") or "").casefold()
    if "below the jd minimum" in gate or "below 60 because" in gate:
        value = min(value, 59.9)
    gaps = critical_gaps
    if gaps is None:
        ai = details.get("semantic_ai") if isinstance(details.get("semantic_ai"), dict) else {}
        gaps = ai.get("critical_gaps") if isinstance(ai, dict) else []
    if gaps:
        value = min(value, 59.0)
    return round(max(0.0, min(100.0, value)), 1)


def score_candidate(requirement: Any, candidate: Any, prepared_requirement: dict[str, Any] | None = None, prepared_candidate: dict[str, Any] | None = None) -> dict[str, Any]:
    """Score transparently, with explicit mandatory coverage and evidence-based gates.

    This remains a ranking aid; the code never turns the score into an automatic hiring decision.
    """
    rctx = prepared_requirement or prepare_requirement(requirement)
    cctx = prepared_candidate or prepare_candidate(candidate)
    candidate_text = cctx["text"]
    normalized_candidate = cctx["normalized_text"]
    skill_terms = rctx["skill_terms"]
    secondary_terms = rctx.get("secondary_skill_terms", skill_terms)
    mandatory_terms = rctx.get("mandatory_skill_terms", [])
    preferred_terms = rctx.get("preferred_skill_terms", [])
    matched = [term for term in skill_terms if _term_matches_normalized(term, normalized_candidate)]
    missing = [term for term in skill_terms if term not in matched]
    mandatory_matched = [term for term in mandatory_terms if _term_matches_normalized(term, normalized_candidate)]
    mandatory_missing = [term for term in mandatory_terms if term not in mandatory_matched]
    preferred_matched = [term for term in preferred_terms if _term_matches_normalized(term, normalized_candidate)]
    preferred_missing = [term for term in preferred_terms if term not in preferred_matched]

    components: dict[str, float | None] = {
        "mandatory_coverage": None, "skills": None, "experience": None,
        "role_evidence": None, "location": None,
    }
    if mandatory_terms and candidate_text.strip():
        components["mandatory_coverage"] = round(100 * len(mandatory_matched) / len(mandatory_terms), 1)
    if secondary_terms and candidate_text.strip():
        components["skills"] = round(100 * sum(_term_matches_normalized(term, normalized_candidate) for term in secondary_terms) / len(secondary_terms), 1)
    elif not mandatory_terms and skill_terms and candidate_text.strip():
        components["skills"] = round(100 * len(matched) / len(skill_terms), 1)

    req_min = rctx["minimum_experience_years"]
    req_max = rctx["maximum_experience_years"]
    cand_exp = cctx["experience_years"]
    if req_min is not None and cand_exp is not None:
        if cand_exp >= req_min:
            exp_score = 100.0 if req_max is None or cand_exp <= req_max else max(75.0, 100.0 - min(25.0, (cand_exp - req_max) * 5))
        else:
            exp_score = max(0.0, 100.0 * cand_exp / max(req_min, 0.1))
        components["experience"] = round(exp_score, 1)

    role_terms = rctx["role_terms"]
    if role_terms and candidate_text.strip():
        seen = [term for term in role_terms if _term_matches_normalized(term, normalized_candidate)]
        components["role_evidence"] = round(100 * len(seen) / len(role_terms), 1)
    else:
        seen = []

    req_location = rctx["location"]
    cand_location = cctx["location"]
    if req_location and cand_location:
        loc_aliases = {"bangalore": "bengaluru", "bengaluru": "bangalore", "madras": "chennai"}
        req_city = loc_aliases.get(req_location.strip(), req_location.strip())
        cand_city = loc_aliases.get(cand_location.strip(), cand_location.strip())
        if req_city in cand_location or cand_city in req_location or req_city == cand_city or any(x in req_location for x in ("remote", "hybrid", "work from home")):
            components["location"] = 100.0
        else:
            components["location"] = 25.0

    if mandatory_terms:
        weights = {"mandatory_coverage": 35.0, "skills": 25.0, "experience": 20.0, "role_evidence": 15.0, "location": 5.0}
    else:
        weights = {"mandatory_coverage": 0.0, "skills": 45.0, "experience": 25.0, "role_evidence": 20.0, "location": 10.0}
    active_weight = sum(weights[k] for k, score in components.items() if score is not None and weights[k] > 0)
    overall = (sum(weights[k] * score for k, score in components.items() if score is not None and weights[k] > 0) / active_weight) if active_weight else 0.0

    missing_signals = list(rctx.get("experience_discrepancies", []))
    if not cctx["has_resume_or_skills"]:
        missing_signals.append("Resume text/skills are missing; score is not evidence-complete.")
    if cand_exp is None:
        missing_signals.append("Candidate experience was not extracted/provided; do not treat it as a failed eligibility requirement.")
    if not candidate.location:
        missing_signals.append("Candidate location was not provided; location fit is unknown, not a mismatch.")
    if not skill_terms:
        missing_signals.append("No clear skill keywords were extracted from the requirement.")
    if mandatory_terms and mandatory_missing:
        missing_signals.append(f"Explicit mandatory skills not evidenced: {', '.join(mandatory_missing[:8])}.")
    if preferred_missing:
        missing_signals.append(f"Preferred skills not evidenced: {', '.join(preferred_missing[:8])}.")

    raw_score = round(overall, 1)
    gate_applied = None
    mandatory_coverage = components["mandatory_coverage"]
    if mandatory_coverage is not None and mandatory_coverage < 50:
        overall = min(overall, 49.9)
        gate_applied = "Score capped below 50 because fewer than half of explicitly mandatory skills are evidenced."
    elif mandatory_coverage is not None and mandatory_coverage < 75:
        overall = min(overall, 69.9)
        gate_applied = "Score capped below 70 because explicit mandatory skill coverage is below 75%."
    if req_min is not None and cand_exp is not None and cand_exp < req_min:
        # Do not silently label clear shortfall as a strong fit. Missing years are
        # unknown and do not trigger this gate.
        overall = min(overall, 59.9)
        gate_applied = (gate_applied + " " if gate_applied else "") + f"Score capped below 60 because extracted experience ({cand_exp:g} years) is below the JD minimum ({req_min:g} years)."
    requirement_has_criteria = bool(skill_terms)
    if not requirement_has_criteria:
        # With no skills to test, the remaining components (often just a stray title-word match)
        # would be renormalised to a meaningless near-100 score. Cap it and say why.
        overall = min(overall, 49.9)
        gate_applied = (gate_applied + " " if gate_applied else "") + "Score capped below 50 because the requirement has no extractable skills, so a fit cannot be established. Add skills or a fuller job description."
    overall = round(max(0.0, min(100.0, overall)), 1)
    recommendation = classify_score(overall, mandatory_coverage, cctx["has_resume_or_skills"] and requirement_has_criteria)

    evidence_by_skill = {term: _evidence_for_term(term, candidate_text) for term in matched}
    evidence_by_skill = {k: v for k, v in evidence_by_skill.items() if v}
    return {
        "overall_score": overall,
        "skill_score": components["skills"] if components["skills"] is not None else components["mandatory_coverage"],
        "experience_score": components["experience"],
        "role_evidence_score": components["role_evidence"],
        "location_score": components["location"],
        "matched_skills": matched,
        "missing_skills": missing,
        "recommendation": recommendation,
        "score_details": {
            "scoring_method": "Evidence-based hybrid-ready score with separate explicit mandatory coverage; not an automated hiring decision",
            "weights_before_renormalization": weights,
            "weights_applied": {k: round(weights[k] / active_weight * 100, 1) for k in weights if components[k] is not None and weights[k] > 0} if active_weight else {},
            "component_scores": components,
            "mandatory_skills": mandatory_terms,
            "mandatory_matched": mandatory_matched,
            "mandatory_missing": mandatory_missing,
            "mandatory_coverage_score": mandatory_coverage,
            "preferred_skills": preferred_terms,
            "preferred_matched": preferred_matched,
            "preferred_missing": preferred_missing,
            "explicit_priority_found_in_jd": bool(mandatory_terms or preferred_terms),
            "raw_weighted_score_before_eligibility_gates": raw_score,
            "eligibility_gate_applied": gate_applied,
            "skill_evidence_snippets": evidence_by_skill,
            "role_evidence_keywords_matched": seen,
            "role_evidence_keywords_considered": role_terms,
            "data_gaps": missing_signals,
            "candidate_experience_basis": candidate.experience_text or "Not stated",
            "source_skill_priority_note": "Customer skill tags with unspecified priority are scored as general skill evidence, not automatically as formal must-haves.",
        },
    }

def build_sourcing_queries(requirement: Any) -> list[str]:
    try:
        analysis = json.loads(requirement.analysis_json or "{}")
    except Exception:
        analysis = {}
    analysis = analysis if isinstance(analysis, dict) else {}
    title = (requirement.job_title or "").strip()
    skills = requirement_skill_terms(analysis, requirement.customer_skills_text or "")
    skills = [s for s in skills if len(s) <= 50][:12]
    top = skills[:4]
    queries = []
    if title and top:
        queries.append(f'"{title}" AND (' + " OR ".join(f'"{s}"' for s in top[:3]) + ")")
    if top:
        queries.append("(" + " OR ".join(f'"{s}"' for s in top[:5]) + ")")
    if title and len(top) > 1:
        queries.append(f'("{title}" OR "{title.replace("Engineer", "Developer")}") AND "{top[0]}" AND "{top[1]}"')
    if not queries and title:
        queries.append(f'"{title}"')
    return _unique(queries)[:3]
