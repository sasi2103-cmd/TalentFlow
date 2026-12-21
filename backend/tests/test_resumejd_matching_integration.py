import unittest
import sqlite3
from app.matching_engine import score_advanced_match


class ResumeJDMatchingIntegrationTests(unittest.TestCase):
    def req(self, **overrides):
        data = {
            "title": "AUTOSAR BSW Engineer",
            "description": "Develop ECU diagnostics and CAN communication software.\nWork on embedded firmware and integration testing.",
            "skills": "AUTOSAR BSW, CAN FD, UDS",
            "desirable_skills": "CANoe, Python",
            "experience_years": 5,
            "max_experience_years": 8,
            "location": "Chennai",
            "education": "B.E",
        }
        data.update(overrides)
        return data

    def resume(self, **overrides):
        data = {
            "text": "8 years experience in automotive ECU development\n"
                    "Worked on AUTOSAR Basic Software and CAN Flexible Data Rate.\n"
                    "Used Vector CANoe and Python for testing.\n"
                    "B.E Electronics, Chennai\nDeveloped ECU diagnostics software.",
            "experience_years": 8,
            "primary_skill": "AUTOSAR BSW",
            "secondary_skills": "CAN FD, CANoe, Python",
        }
        data.update(overrides)
        return data

    def test_aliases_and_evidence_are_preserved(self):
        result = score_advanced_match(self.req(), self.resume())
        self.assertIn("AUTOSAR BSW", result["matched"])
        self.assertIn("CAN FD", result["matched"])
        self.assertIn("UDS", result["missing"])
        self.assertIn("CANoe", result["desirable_matched"])
        self.assertFalse(result["must_have_pass"])
        self.assertEqual(result["skill_score"], result["mandatory_coverage_score"])
        self.assertTrue(any(x["evidence"] for x in result["skill_evidence"]))

    def test_mandatory_skill_gate_caps_score(self):
        result = score_advanced_match(self.req(), self.resume(text="5 years experience\nAUTOSAR Basic Software", secondary_skills=""))
        self.assertLessEqual(result["score"], 69.9)
        self.assertTrue(result["eligibility_gate_applied"])

    def test_below_minimum_experience_caps_score(self):
        result = score_advanced_match(self.req(), self.resume(experience_years=2, text="2 years experience\nAUTOSAR BSW CAN FD UDS"))
        self.assertLessEqual(result["score"], 59.9)

    def test_unknown_experience_is_not_treated_as_zero_years(self):
        result = score_advanced_match(self.req(), self.resume(experience_years=0))
        self.assertIn("Candidate experience was not extracted/provided; do not treat it as a failed eligibility requirement.", result["score_details"]["data_gaps"])
        self.assertIsNone(result["score_details"]["component_scores"]["experience"])

    def test_no_skill_requirement_does_not_create_false_high_score(self):
        result = score_advanced_match(self.req(skills="", desirable_skills=""), self.resume())
        self.assertLessEqual(result["score"], 49.9)


    def test_sqlite_row_compatibility_matches_api_contract(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("CREATE TABLE requirements (title TEXT, description TEXT, skills TEXT, desirable_skills TEXT, experience_years INTEGER, max_experience_years INTEGER, location TEXT, education TEXT)")
        connection.execute("CREATE TABLE resumes (text TEXT, experience_years INTEGER, primary_skill TEXT, secondary_skills TEXT)")
        connection.execute("INSERT INTO requirements VALUES (?, ?, ?, ?, ?, ?, ?, ?)", tuple(self.req().values()))
        connection.execute("INSERT INTO resumes VALUES (?, ?, ?, ?)", tuple(self.resume().values()))
        req = connection.execute("SELECT * FROM requirements").fetchone()
        resume = connection.execute("SELECT * FROM resumes").fetchone()
        result = score_advanced_match(req, resume)
        self.assertIsInstance(result["score"], float)
        self.assertIn("UDS", result["missing"])
        connection.close()

    def test_weights_are_normalized_and_legacy_api_keys_exist(self):
        result = score_advanced_match(self.req(), self.resume())
        self.assertAlmostEqual(sum(result["weights"].values()), 100.0, places=1)
        for key in ("score", "skill_score", "exp_score", "loc_score", "matched", "missing", "factor_scores", "skill_evidence", "recommendations", "must_have_pass"):
            self.assertIn(key, result)


if __name__ == "__main__":
    unittest.main()
