"""TalentFlow local AI integration using Ollama.

The request format follows the earlier test_jd_extraction.py approach:
POST /api/chat, JSON mode, stream=false, low temperature, bounded context,
and parsing message.content. It additionally captures thinking/empty-content
diagnostics and retries with a compact prompt.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

_LAST_AI_ERROR = ""


def last_ai_error() -> str:
    return _LAST_AI_ERROR


def provider_mode() -> str:
    return os.getenv("TALENTFLOW_AI_PROVIDER", "auto").strip().lower()


def ollama_model() -> str:
    # qwen3.5:2b is the model verified by the user's direct PowerShell test.
    return os.getenv("OLLAMA_MODEL", "qwen3.5:2b").strip() or "qwen3.5:2b"


def ollama_base_url() -> str:
    return os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip().rstrip("/")


def _prompt(text: str, compact: bool = False) -> str:
    if compact:
        return f"""You are a technical recruitment analyst.
Analyse the job description and return ONLY valid JSON with this shape:
{{
  "skills": [
    {{
      "skill_name": "skill name",
      "importance": "Mandatory or Desirable",
      "category": "Engineering|Programming|Protocols|Tools|Testing|Other",
      "description": "short explanation",
      "synonyms": [],
      "source_evidence": "short phrase copied from the JD",
      "confidence": 0.8,
      "minimum_proficiency": 3
    }}
  ],
  "soft_skills": [],
  "education": "",
  "experience_years": 0,
  "domain_knowledge": [],
  "notes": []
}}
Rules:
- Only include skills supported by the JD.
- Mandatory means explicitly required, essential, must-have or in required qualifications.
- Desirable means preferred, added advantage, nice-to-have or optional.
- If a technical skill is stated as a required qualification, classify it Mandatory.
- Do not classify a job title as a skill.
- Keep education, experience, soft skills and domain knowledge separate.
- Quote short source evidence from the JD; never invent evidence.
- Return 0 if experience is not stated.
JOB DESCRIPTION:
{text[:16000]}
"""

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
- Group tightly related subtopics when they are components of one capability.
- Keep soft skills, education, experience and domain knowledge outside the technical skills list.
- Keep evidence concise and quote only text present in the JD.
- Use an empty string for unknown education; use 0 for experience not explicitly stated.
- Do not assign arbitrary weights; weights will be calculated by TalentFlow.
- Return no markdown fences.

CUSTOMER JD:
{text[:26000]}
"""


def _extract_message_content(raw: Any) -> str:
    """Read Ollama message.content and preserve useful diagnostics on empty output."""
    if not isinstance(raw, dict):
        raise ValueError(f"Ollama returned unexpected response type: {type(raw).__name__}")
    message = raw.get("message")
    if not isinstance(message, dict):
        raise ValueError(f"Ollama response has no message object. Keys: {list(raw.keys())[:12]}")
    content = message.get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()

    thinking = message.get("thinking")
    if isinstance(thinking, str) and thinking.strip():
        raise ValueError(
            "Ollama returned empty message.content but did return message.thinking "
            f"({len(thinking)} characters). The model may be spending output on thinking."
        )
    raise ValueError(
        "Ollama returned empty message.content. "
        f"done_reason={raw.get('done_reason')!r}; "
        f"prompt_eval_count={raw.get('prompt_eval_count')!r}; "
        f"eval_count={raw.get('eval_count')!r}"
    )


def _clean_analysis(result: Any) -> dict[str, Any]:
    if not isinstance(result, dict) or not isinstance(result.get("skills"), list):
        raise ValueError("Model JSON must be an object containing a skills array.")

    cleaned = []
    seen = set()
    for item in result["skills"]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("skill_name") or item.get("name") or "").strip()
        key = name.casefold()
        if not name or key in seen:
            continue
        seen.add(key)

        raw_importance = str(item.get("importance") or "Mandatory").strip().lower()
        importance = (
            "Desirable"
            if raw_importance in {"desirable", "preferred", "nice to have", "good to have", "optional"}
            else "Mandatory"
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
        raise ValueError("Model returned a skills array, but no usable skill names were found.")

    def clean_list(key: str, limit: int, max_len: int):
        value = result.get(key, [])
        if not isinstance(value, list):
            return []
        return [str(x)[:max_len] for x in value if str(x).strip()][:limit]

    return {
        "skills": cleaned,
        "soft_skills": clean_list("soft_skills", 30, 120),
        "education": str(result.get("education") or "")[:300],
        "experience_years": _safe_years(result.get("experience_years")),
        "domain_knowledge": clean_list("domain_knowledge", 30, 120),
        "notes": clean_list("notes", 20, 500),
        "provider": "ollama",
        "model": ollama_model(),
    }


def _safe_years(value: Any) -> int:
    try:
        return max(0, min(50, int(float(value or 0))))
    except (TypeError, ValueError):
        return 0


def _call_ollama(prompt: str, timeout: float) -> dict[str, Any]:
    """Single Ollama request using the earlier tested /api/chat request structure."""
    payload = {
        "model": ollama_model(),
        "messages": [
            {
                "role": "system",
                "content": "You are a precise technical recruitment analyst. Return valid JSON only.",
            },
            {"role": "user", "content": prompt},
        ],
        "format": "json",
        "stream": False,
        # think:false avoids empty message.content on reasoning models where supported.
        "think": False,
        "options": {
            "temperature": 0,
            "num_ctx": 2048,
            "num_predict": 2048,
        },
    }
    request = urllib.request.Request(
        ollama_base_url() + "/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw_body = response.read().decode("utf-8", errors="replace")
    try:
        raw = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Ollama HTTP response was not valid JSON: {exc}; body preview={raw_body[:500]!r}"
        ) from exc

    content = _extract_message_content(raw)
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Ollama message.content was not valid JSON: {exc}; content preview={content[:700]!r}"
        ) from exc
    return _clean_analysis(parsed)


def analyze_jd_with_ollama(text: str, timeout: float = 240.0) -> dict[str, Any] | None:
    """Analyse JD with Ollama; retry once using the compact prompt and expose failure reason."""
    global _LAST_AI_ERROR
    _LAST_AI_ERROR = ""

    mode = provider_mode()
    if mode not in {"auto", "ollama", "local-ai"}:
        _LAST_AI_ERROR = f"TALENTFLOW_AI_PROVIDER='{mode}' does not enable Ollama."
        return None
    if not str(text or "").strip():
        _LAST_AI_ERROR = "No JD text was supplied."
        return None

    errors = []
    for attempt, compact in enumerate((False, True), start=1):
        try:
            result = _call_ollama(_prompt(text, compact=compact), timeout)
            result["attempt"] = attempt
            return result
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")

    _LAST_AI_ERROR = " | ".join(errors)[:1600] or "Unknown Ollama analysis failure."
    return None
