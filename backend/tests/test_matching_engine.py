import unittest
from app.matching_engine import score_advanced_match


class AdvancedMatchingTests(unittest.TestCase):
    def setUp(self):
        self.requirement = {
            "title": "AUTOSAR BSW Engineer",
            "description": "Develop ECU diagnostics and CAN communication software",
            "skills": "AUTOSAR BSW, CAN FD, UDS",
            "desirable_skills": "CANoe, Python",
            "experience_years": 5,
            "max_experience_years": 8,
            "location": "Chennai",
            "education": "B.E",
        }
        self.resume = {
            "text": "Candidate summary\n8 years experience in automotive ECU development\n"
                    "Worked on AUTOSAR Basic Software and CAN Flexible Data Rate.\n"
                    "Used Vector CANoe and Python for testing.\nB.E Electronics, Chennai\n"
                    "Developed ECU diagnostics software.",
            "experience_years": 8,
        }

    def test_aliases_and_evidence(self):
        result = score_advanced_match(self.requirement, self.resume)
        self.assertEqual(result["matched"], ["AUTOSAR BSW", "CAN FD", "CANoe", "Python"])
        self.assertEqual(result["missing"], ["UDS"])
        self.assertIn("CANoe", result["desirable_matched"])
        self.assertFalse(result["must_have_pass"])
        self.assertTrue(result["skill_evidence"][0]["evidence"])

    def test_score_is_bounded_and_weights_total_100(self):
        result = score_advanced_match(self.requirement, self.resume)
        self.assertGreaterEqual(result["score"], 0)
        self.assertLessEqual(result["score"], 100)
        self.assertEqual(sum(result["weights"].values()), 100)


if __name__ == "__main__":
    unittest.main()
