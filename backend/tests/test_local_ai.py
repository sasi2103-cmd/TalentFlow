
import json
import os
import unittest
from unittest.mock import patch

from app import local_ai


class LocalAITests(unittest.TestCase):

    def test_provider_defaults_to_auto(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(local_ai.provider_mode(), "auto")

    def test_experience_extraction(self):
        self.assertEqual(
            local_ai._experience("5 to 8 years of experience"),
            (5, 8)
        )

    def test_skill_normalization_and_importance(self):

        jd = """
Mandatory Skills:
C++11

Preferred Skills:
GitHub
"""

        fake_content = {
            "skills": [
                {
                    "skill_name": "C++11",
                    "category": "Programming",
                    "importance": "Mandatory",
                    "source_evidence": "C++11",
                    "minimum_experience_years": 0
                },
                {
                    "skill_name": "GitHub",
                    "category": "Tools",
                    "importance": "Desirable",
                    "source_evidence": "GitHub",
                    "minimum_experience_years": 0
                },
                {
                    "skill_name": "C++11",
                    "category": "Programming",
                    "importance": "Mandatory",
                    "source_evidence": "C++11",
                    "minimum_experience_years": 0
                }
            ],
            "experience_years": 0,
            "max_experience_years": 0,
            "education": "",
            "domain": "Software",
            "notes": []
        }

        fake_response = {
            "message": {
                "content": json.dumps(fake_content)
            }
        }

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(fake_response).encode()

        with patch.object(
            local_ai.urllib.request,
            "urlopen",
            return_value=FakeResponse()
        ):
            with patch.dict(
                os.environ,
                {"TALENTFLOW_AI_PROVIDER": "ollama"}
            ):
                result = local_ai.analyze_jd_with_ollama(
                    jd,
                    timeout=60
                )

        self.assertIsNotNone(result)

        self.assertEqual(
            [x["skill_name"] for x in result["skills"]],
            ["C++11", "GitHub"]
        )

        self.assertEqual(
            result["mandatory_skills"],
            ["C++11"]
        )

        self.assertEqual(
            result["desirable_skills"],
            ["GitHub"]
        )

        self.assertEqual(
            result["provider"],
            "ollama+evidence-validation"
        )


if __name__ == "__main__":
    unittest.main()
