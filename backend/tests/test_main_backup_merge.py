import sqlite3
import unittest

from app.main import _find_resume_duplicate, _redact_customers


class BackupMergeTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("""CREATE TABLE resumes (
            id INTEGER PRIMARY KEY, name TEXT, filename TEXT, owner_vendor_id INTEGER,
            resume_hash TEXT, email TEXT, phone TEXT
        )""")
        self.conn.execute(
            "INSERT INTO resumes(id,name,filename,owner_vendor_id,resume_hash,email,phone) VALUES(1,'Candidate A','a.pdf',2,'hash-a','a@example.com','+91 98765-43210')"
        )

    def tearDown(self):
        self.conn.close()

    def test_duplicate_phone_compares_last_ten_digits(self):
        row, reason = _find_resume_duplicate(self.conn, "new-hash", "other@example.com", "09876543210")
        self.assertIsNotNone(row)
        self.assertEqual(row["id"], 1)
        self.assertEqual(reason, "same phone number")

    def test_customer_names_are_redacted_from_vendor_text(self):
        self.assertEqual(_redact_customers("Bosch ADAS role (Bosch)", ["Bosch"]), "the customer ADAS role")


if __name__ == "__main__":
    unittest.main()
