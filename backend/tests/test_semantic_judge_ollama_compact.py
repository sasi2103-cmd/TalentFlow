"""Regression tests for compact Ollama judgment output."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.semantic_judge import (
    OLLAMA_COMPACT_SCHEMA,
    _candidate_payload,
    _call_ollama,
    hybrid_score,
    _normalise_ollama_judgment,
    semantic_ai_status,
)


class FakeResponse:
    def __init__(self, content, done_reason="stop"):
        self.payload = {"message": {"content": content}, "done_reason": done_reason}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class OllamaCompactJudgmentTests(unittest.TestCase):
    def test_talentflow_ollama_settings_configure_semantic_judgment(self):
        class TagsResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return b'{"models":[{"name":"qwen2.5:3b"}]}'

        with patch.dict("os.environ", {
            "TALENTFLOW_AI_PROVIDER": "auto",
            "OLLAMA_MODEL": "qwen2.5:3b",
            "OLLAMA_BASE_URL": "http://127.0.0.1:11434/",
        }, clear=True):
            with patch("app.semantic_judge.urllib.request.urlopen", return_value=TagsResponse()):
                status = semantic_ai_status()
        self.assertTrue(status["configured"])
        self.assertEqual(status["model"], "qwen2.5:3b")
        self.assertEqual(status["base_url"], "http://127.0.0.1:11434")
        self.assertFalse(status["provider_key_required"])

    def test_candidate_payload_redacts_contact_and_name(self):
        payload = _candidate_payload(SimpleNamespace(
            candidate_name="Asha Kumar",
            skills_text="Asha Kumar, Python, asha@example.com, +91 9876543210",
            resume_text="Asha Kumar\nEmail: asha@example.com\nPhone: +91 9876543210\nPython developer",
        ))
        combined = payload["resume_text"] + payload["skills_list"]
        self.assertNotIn("Asha Kumar", combined)
        self.assertNotIn("asha@example.com", combined)
        self.assertNotIn("9876543210", combined)

    def test_critical_gap_caps_hybrid_score(self):
        self.assertEqual(hybrid_score(92, 98, ["mandatory skill not evidenced"]), 59.0)
        self.assertEqual(hybrid_score(80, 70, []), 74.0)

    def test_compact_fields_expand_to_existing_ui_shape(self):
        result = _normalise_ollama_judgment({
            "verdict": "Potential match",
            "semantic_score": 67,
            "summary": "Relevant Linux and automation experience; review kernel depth.",
            "strengths": ["Linux services"],
            "assessments": [{
                "requirement": "Linux debugging",
                "status": "evidenced",
                "evidence": "Used dmesg and kernel logs",
                "reason": "Directly relevant troubleshooting evidence",
            }],
            "gaps": ["No clear patch-management ownership"],
            "confidence": "Medium",
            "evidence_sufficiency": "Partial",
        })
        self.assertEqual(result["semantic_score"], 67)
        self.assertEqual(result["critical_gaps"], ["No clear patch-management ownership"])
        self.assertEqual(result["requirement_assessments"][0]["resume_evidence"], "Used dmesg and kernel logs")
        self.assertEqual(result["requirement_assessments"][0]["explanation"], "Directly relevant troubleshooting evidence")
        self.assertEqual(result["follow_up_questions"], [])
        self.assertEqual(result["other_gaps_or_uncertainties"], [])

    def test_ollama_uses_compact_schema_and_returns_normalized_json(self):
        captured = []
        compact_output = json.dumps({
            "verdict": "Potential match",
            "semantic_score": 70,
            "summary": "Resume evidences Linux administration and patching.",
            "strengths": ["Linux administration"],
            "assessments": [{
                "requirement": "Patch management",
                "status": "partially evidenced",
                "evidence": "Linux updates and troubleshooting",
                "reason": "Related but ownership is not explicit",
            }],
            "gaps": ["Enterprise patch lifecycle unclear"],
            "confidence": "Medium",
            "evidence_sufficiency": "Partial",
        })

        def fake_urlopen(request, timeout):
            captured.append(json.loads(request.data.decode("utf-8")))
            return FakeResponse(compact_output)

        payload = {
            "job_requirement": {"job_title": "IT Patch", "job_description": "Patch management, Linux administration"},
            "candidate_profile": {"current_title": "Linux Engineer", "resume_text": "Linux updates and troubleshooting"},
        }
        with patch("app.semantic_judge.urllib.request.urlopen", side_effect=fake_urlopen):
            result = json.loads(_call_ollama(payload, "qwen3.5:2b", "http://localhost:11434"))

        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0]["format"], OLLAMA_COMPACT_SCHEMA)
        self.assertEqual(result["semantic_score"], 70)
        self.assertIn("requirement_assessments", result)
        self.assertEqual(result["critical_gaps"], ["Enterprise patch lifecycle unclear"])

    def test_token_limit_error_no_longer_recommends_lower_token_limit(self):
        def fake_urlopen(request, timeout):
            return FakeResponse('{"summary":"truncated', done_reason="length")

        payload = {"job_requirement": {"job_title": "Developer"}, "candidate_profile": {"resume_text": "Linux"}}
        with patch("app.semantic_judge.urllib.request.urlopen", side_effect=fake_urlopen):
            with self.assertRaises(Exception) as ctx:
                _call_ollama(payload, "qwen3.5:2b", "http://localhost:11434")
        self.assertIn("output token limit", str(ctx.exception))
        self.assertNotIn("Reduce SEMANTIC_AI_NUM_PREDICT to 500", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
