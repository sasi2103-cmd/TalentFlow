"""Free local AI integration for TalentFlow using Ollama.

Provider modes:
- auto (default): try Ollama; caller falls back to deterministic local rules.
- ollama: require local Ollama; caller may still fall back if configured.
- local: skip model calls.
- openai: reserved optional provider; not used by the free local path.

No API key is needed for Ollama.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

_LAST_AI_ERROR = ""

def last_ai_error() -> str:
    """Return the most recent local JD-analysis failure for troubleshooting."""
    return _LAST_AI_ERROR


def provider_mode() -> str:
    return os.getenv("TALENTFLOW_AI_PROVIDER", "auto").strip().lower()


def ollama_model() -> str:
    return os.getenv("OLLAMA_MODEL", "qwen3.5:2b").strip() or "qwen3.5:2b"


def ollama_base_url() -> str:
    return os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")


def _prompt(text: str) -> str:
    return f"""You are an expert technical recruitment analyst. Analyse the customer job description below and return ONLY valid JSON.

Required JSON shape:
{{
  "skills": [
    {{
      "skill_name": "canonical, concise skill name",
      "category": "Programming|Automotive|Protocols|Testing|Tools|Standards|Engineering|Domain|Other",
      "importance": "Mandatory or Desirable",
      "description": "what the candidate is expected to know or do",
      "synonyms": ["specific equivalent terms"],
      "source_evidence": "short exact phrase from the supplied JD supporting this classification",
      "confidence": 0.0,
      "minimum_proficiency": 1
    }}
  ],
  "soft_skills": ["..."],
  "education": "...",
  "experience_years": 0,
  "domain_knowledge": ["..."],
  "notes": ["ambiguities or missing details"]
}}

Rules:
- Never invent skills, standards, tools, experience, or qualifications not present or clearly implied by the JD.
- Use Mandatory only for explicit required/must-have/essential language, or skills clearly stated under a Mandatory/Required section.
- Use Desirable for added advantage, preferred, good-to-have, optional, plus-point language.
- If the supplied text contains only a list of customer-required skills and no preferred section, classify those listed skills as Mandatory.
- Do NOT classify the job title or generic role name as a technical skill.
- Group tightly related subtopics when they are components of one capability. For example, templates, STL, containers, lambda functions, exception handling and memory management may be grouped under Advanced C++ concepts, with the components in the description/synonyms. Do not create dozens of tiny skills.
- Keep distinct standards/regulations separately identifiable when they are individually named (e.g. ISO 26262, UNECE R79).
- Keep soft skills, education, experience and domain knowledge outside the technical skills list.
- Keep evidence concise and quote only text present in the JD.
- Use an empty string for unknown education; use 0 for experience not explicitly stated.
- Do not assign arbitrary weights; weights will be calculated by TalentFlow.
- Return no markdown fences.

CUSTOMER JD:
{text[:26000]}
"""


def analyze_jd_with_ollama(text: str, timeout: float = 240.0) -> dict[str, Any] | None:
    """Analyse a JD with Ollama. Retry once with a compact prompt if the detailed
    response is malformed or incomplete. Return None only after recording a reason.
    """
    global _LAST_AI_ERROR
    _LAST_AI_ERROR = ""

    if provider_mode() not in {"auto", "ollama", "local-ai"}:
        _LAST_AI_ERROR = f"AI provider mode '{provider_mode()}' does not enable Ollama."
        return None

    if not str(text or "").strip():
        _LAST_AI_ERROR = "No JD text was supplied."
        return None

    url = ollama_base_url() + "/api/chat"
    detailed_prompt = _prompt(text)
    compact_prompt = f"""Analyse this job description for technical recruitment.
Return ONLY valid JSON in this exact shape:
{{
 "skills":[
  {{"skill_name":"Verilog","importance":"Mandatory","category":"Engineering",
    "description":"RTL coding language","synonyms":[],"source_evidence":"exact JD phrase",
    "confidence":0.9,"minimum_proficiency":3}}
 ],
 "soft_skills":[],
 "education":"",
 "experience_years":8,
 "domain_knowledge":[],
 "notes":[]
}}
Rules:
- Only include skills supported by the JD.
- Mandatory means required/essential or listed in required qualifications.
- Desirable means preferred/added advantage/good to have.
- Keep soft skills and domain knowledge separate from technical skills.
- Use exact short evidence phrases from the JD.
- If experience is not stated, use 0. Do not infer it from the title.
JOB DESCRIPTION:
{text[:16000]}
"""

    errors = []
    for attempt, prompt in enumerate((detailed_prompt, compact_prompt), start=1):
        payload = {
            "model": ollama_model(),
            "messages": [
                {"role": "system", "content": "You are a precise technical recruitment analyst. Return valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.1, "num_ctx": 4096},
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = json.loads(response.read().decode("utf-8"))

            content = raw.get("message", {}).get("content", "")
            if not content:
                raise ValueError("Ollama returned an empty message.content field.")
            result = json.loads(content)

            if not isinstance(result, dict) or not isinstance(result.get("skills"), list):
                raise ValueError("Model JSON did not contain a skills array.")

            cleaned = []
            seen = set()
            for item in result["skills"]:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("skill_name") or "").strip()
                key = name.casefold()
                if not name or key in seen:
                    continue
                seen.add(key)
                importance_raw = str(item.get("importance") or "Mandatory").strip().lower()
                importance = (
                    "Desirable" if importance_raw in {
                        "desirable", "preferred", "nice to have", "good to have", "optional"
                    } else "Mandatory"
                )
                try:
                    confidence = max(0.0, min(1.0, float(item.get("confidence", 0.65))))
                except (TypeError, ValueError):
                    confidence = 0.65
                try:
                    proficiency = max(1, min(5, int(item.get("minimum_proficiency", 3))))
                except (TypeError, ValueError):
                    proficiency = 3
                synonyms = item.get("synonyms", [])
                if not isinstance(synonyms, list):
                    synonyms = []
                cleaned.append({
                    "skill_name": name[:120],
                    "category": str(item.get("category") or "Technical")[:80],
                    "importance": importance,
                    "description": str(item.get("description") or "")[:1000],
                    "synonyms": [str(x)[:120] for x in synonyms[:20] if str(x).strip()],
                    "source_evidence": str(item.get("source_evidence") or "")[:1000],
                    "confidence": confidence,
                    "minimum_proficiency": proficiency,
                })

            if not cleaned:
                raise ValueError("Model returned a skills array, but no usable skill names.")

            _LAST_AI_ERROR = ""
            return {
                "skills": cleaned,
                "soft_skills": [str(x)[:120] for x in result.get("soft_skills", []) if str(x).strip()][:30]
                    if isinstance(result.get("soft_skills", []), list) else [],
                "education": str(result.get("education") or "")[:300],
                "experience_years": _safe_years(result.get("experience_years")),
                "domain_knowledge": [str(x)[:120] for x in result.get("domain_knowledge", []) if str(x).strip()][:30]
                    if isinstance(result.get("domain_knowledge", []), list) else [],
                "notes": [str(x)[:500] for x in result.get("notes", []) if str(x).strip()][:20]
                    if isinstance(result.get("notes", []), list) else [],
                "provider": "ollama",
                "model": ollama_model(),
                "attempt": attempt,
            }

        except Exception as exc:
            errors.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")

    _LAST_AI_ERROR = " | ".join(errors)[:1200] or "Unknown Ollama analysis failure."
    return None


def _safe_years(value: Any) -> int:
    try:
        return max(0, min(50, int(float(value or 0))))
    except (TypeError, ValueError):
        return 0
