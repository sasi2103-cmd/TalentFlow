import unittest
from app.validation_engine import validate_jd, validate_profile


class ValidationEngineTests(unittest.TestCase):
    def test_jd_flags_missing_fields_and_keeps_skill_classification(self):
        req = {"req_id":"SOW-123", "title":"Embedded Engineer", "description":"Build and integrate embedded software components for an automotive ECU." * 2,
               "skills":"Embedded C, CAN", "desirable_skills":"Python", "experience_years":3, "max_experience_years":6, "location":"Chennai"}
        result = validate_jd(req)
        self.assertEqual(result["classification"]["mandatory_skills"], ["Embedded C", "CAN"])
        self.assertEqual(result["classification"]["preferred_skills"], ["Python"])
        self.assertIn(result["status"], {"validated", "needs_review"})

    def test_jd_does_not_invent_mandatory_skills(self):
        req = {"req_id":"SOW-1", "title":"Developer", "description":"Must have strong experience in Python and Linux. Preferred skills include Docker."}
        result = validate_jd(req)
        self.assertEqual(result["classification"]["mandatory_skills"], [])
        self.assertEqual(result["classification"]["preferred_skills"], [])
        codes = {x["code"] for x in result["findings"]}
        self.assertIn("mandatory_not_structured", codes)
        self.assertIn("preferred_not_structured", codes)

    def test_profile_missing_contact_is_review_not_rejection(self):
        resume = {"name":"Name Not Identified", "email":"", "phone":"", "text":"Embedded C developer. AUTOSAR BSW integration and CAN diagnostics. " * 8, "experience_years":0}
        result = validate_profile(resume)
        self.assertEqual(result["status"], "needs_review")
        self.assertTrue(any(x["code"] == "email_missing_or_invalid" for x in result["findings"]))
        self.assertIn("not an automatic rejection", result["recommendation"])

    def test_profile_pair_returns_match_evidence(self):
        req = {"req_id":"SOW-2", "title":"Embedded Engineer", "skills":"Embedded C, CAN", "desirable_skills":"Python", "experience_years":3, "max_experience_years":0, "location":"Chennai", "description":"Embedded software integration and diagnostics"}
        resume = {"name":"A Person", "email":"a.person@example.com", "phone":"+91 9876543210", "text":"Embedded C developer\nCAN diagnostics\nChennai\nProject integration and validation\n" * 15, "experience_years":5, "primary_skill":"Embedded C", "secondary_skills":"CAN"}
        result = validate_profile(resume, req)
        self.assertIsInstance(result["match"], dict)
        self.assertIn("score", result["match"])
        self.assertEqual(result["match"]["mandatory_missing"], [])

    def test_full_adas_jd_classifies_mandatory_preferred_and_soft_skills(self):
        jd = """Job Description – B.E in E&C
Technical
Mandatory Skills
- Hands-on C++11 coding.
- Good Communication & Analytical skills.
- Ability to work independently.
- ADAS development experience.
- ADAS standards knowhow (NCAP, ISO 26262, UNECE Regulations (R79, R152, R157))
- Experience with Behavior model functions & standards (e.g. Behavior Prediction, Potential object selection, Predictive Modeling, Criticality assessment for ADAS features).
- Hands-on Python scripting.
- Hands-on experience in Advanced C++ concepts (templates, inheritances involving templates, STL, Containers, Lambda functions, exception handling, memory management, data structures…), data structure and algorithm concepts for development.
Added advantage-
- Experience with Software Configuration Management tools like GITHUB.
- Experience with unit testing / SW testing using Google tests.
- Familiar with Atlassian tool chain – JIRA, Bitbucket
- Knowledge of MATLAB scripting.
- Design patterns
Additional Information:
"""
        req = {"req_id":"SOW_JD_6520_2026_9823", "title":"Domain Specific Function Development",
               "skills":"C++ prog - 9 +, ADAS dev exp - 9 +, Python scripting - 9 +, Unit testing / Static analysis - 6 +, JIRA, Bitbucket",
               "experience_years":9, "desirable_skills":"", "location":""}
        result = validate_jd(req, jd)
        cls = result["classification"]
        self.assertEqual(result["requirement_type"], "full_jd")
        self.assertIn("C++11 coding", cls["mandatory_skills"])
        self.assertIn("ADAS development", cls["mandatory_skills"])
        self.assertIn("Python scripting", cls["mandatory_skills"])
        self.assertIn("GitHub", cls["preferred_skills"])
        self.assertIn("Google Test", cls["preferred_skills"])
        self.assertIn("JIRA", cls["preferred_skills"])
        self.assertIn("Bitbucket", cls["preferred_skills"])
        self.assertIn("Communication skills", cls["soft_skills"])
        self.assertEqual(cls["experience_years"], 0)  # don't trust stale '9+' parser fragments

    def test_skills_only_sow_is_valid_without_narrative_jd(self):
        req = {"req_id":"SOW-ONLY-1", "title":"Embedded Engineer", "skills":"ADAS, Embedded C, AUTOSAR"}
        result = validate_jd(req)
        self.assertEqual(result["requirement_type"], "skills_only")
        self.assertEqual(result["classification"]["mandatory_skills"], ["ADAS", "Embedded C", "AUTOSAR"])
        self.assertTrue(any(x["code"] == "skills_only_requirement" for x in result["findings"]))


if __name__ == "__main__":
    unittest.main()
