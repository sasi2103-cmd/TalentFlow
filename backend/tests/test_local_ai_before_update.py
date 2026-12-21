import json
import os
import unittest
from unittest.mock import patch

from app import local_ai


class LocalAITests(unittest.TestCase):
    def test_provider_defaults_to_auto(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(local_ai.provider_mode(), "auto")

    def test_safe_years(self):
        self.assertEqual(local_ai._safe_years("5"), 5)
        self.assertEqual(local_ai._safe_years("unknown"), 0)
        self.assertEqual(local_ai._safe_years(99), 50)

    def test_skill_normalization_and_importance(self):
        fake_response = {
            "message": {"content": json.dumps({
                "skills": [
                    {"skill_name": "C++11", "importance": "Mandatory", "confidence": 0.9},
                    {"skill_name": "GitHub", "importance": "Preferred", "confidence": 0.8},
                    {"skill_name": "C++11", "importance": "Mandatory"}
                ],
                "soft_skills": ["Communication"],
                "education": "B.E. E&C",
                "experience_years": 0,
                "domain_knowledge": ["ADAS"],
                "notes": []
            })}
        }
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return json.dumps(fake_response).encode()
        with patch.object(local_ai.urllib.request, "urlopen", return_value=FakeResponse()):
            with patch.dict(os.environ, {"TALENTFLOW_AI_PROVIDER": "ollama"}):
                result = local_ai.analyze_jd_with_ollama("C++11 required; GitHub preferred", timeout=0.1)
        self.assertIsNotNone(result)
        self.assertEqual([x["skill_name"] for x in result["skills"]], ["C++11", "GitHub"])
        self.assertEqual(result["skills"][1]["importance"], "Desirable")
        self.assertEqual(result["provider"], "ollama")


if __name__ == "__main__":
    unittest.main()
