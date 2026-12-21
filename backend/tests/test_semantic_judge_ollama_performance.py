"""Regression tests for compact, timeout-resilient Ollama semantic judgments."""
import json
import os
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from app.semantic_judge import _compact_ollama_payload, _call_ollama


class FakeResponse:
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return json.dumps({"message": {"content": '{"ok": true}'}}).encode()


class OllamaPerformanceTests(unittest.TestCase):
    def test_compact_payload_trims_large_text_and_lists(self):
        payload = {
            "job_requirement": {
                "job_title": "Linux Developer",
                "job_description": "J" * 12000,
                "customer_skill_tags_priority_unspecified_unless_jd_says_otherwise": "S" * 4000,
                "explicit_mandatory_skills": [f"skill-{i}" for i in range(25)],
                "explicit_preferred_skills": [], "responsibilities_extracted": [f"responsibility-{i}" for i in range(20)],
            },
            "candidate_profile": {"resume_text": "R" * 25000, "skills_list": "K" * 5000},
        }
        compact = _compact_ollama_payload(payload)
        self.assertLessEqual(len(compact["job_requirement"]["job_description"]), 4200)
        self.assertLessEqual(len(compact["candidate_profile"]["resume_text"]), 4500)
        self.assertEqual(len(compact["job_requirement"]["explicit_mandatory_skills"]), 9)  # 8 plus a truncation note
        self.assertLessEqual(len(compact["job_requirement"]["responsibilities_extracted"]), 7)

    def test_ollama_request_uses_bounded_context_and_output(self):
        payload = {"job_requirement": {"job_title": "Linux Developer", "job_description": "Linux driver"}, "candidate_profile": {"resume_text": "Developed Linux drivers"}}
        captured = {}
        def fake_urlopen(request, timeout):
            captured["body"] = json.loads(request.data.decode())
            captured["timeout"] = timeout
            return FakeResponse()
        with patch.dict(os.environ, {"SEMANTIC_AI_TIMEOUT_SECONDS": "600", "SEMANTIC_AI_NUM_CTX": "12288", "SEMANTIC_AI_NUM_PREDICT": "1400"}, clear=True):
            with patch("app.semantic_judge.urllib.request.urlopen", side_effect=fake_urlopen):
                result = _call_ollama(payload, "qwen3.5:4b", "http://localhost:11434")
        parsed_result = json.loads(result)
        self.assertEqual(parsed_result["semantic_score"], 0)
        self.assertIn("requirement_assessments", parsed_result)
        self.assertIn("verdict", parsed_result)
        self.assertEqual(captured["timeout"], 300)
        self.assertEqual(captured["body"]["options"]["num_ctx"], 4096)
        self.assertEqual(captured["body"]["options"]["num_predict"], 900)
        self.assertIs(captured["body"]["think"], False)
        self.assertEqual(captured["body"]["keep_alive"], "10m")

    def test_timeout_error_is_actionable(self):
        payload = {"job_requirement": {"job_title": "Linux Developer", "job_description": "Linux driver"}, "candidate_profile": {"resume_text": "Developed Linux drivers"}}
        with patch.dict(os.environ, {"SEMANTIC_AI_TIMEOUT_SECONDS": "60"}, clear=True):
            with patch("app.semantic_judge.urllib.request.urlopen", side_effect=TimeoutError("timed out")):
                with self.assertRaisesRegex(Exception, "Ollama did not finish"):
                    _call_ollama(payload, "qwen3.5:4b", "http://localhost:11434")


if __name__ == "__main__":
    unittest.main()
