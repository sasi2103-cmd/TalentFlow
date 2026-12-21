TalentFlow resume contact extraction and duplicate-profile enrichment patch

Files in this patch:
  backend/app/resume_parser.py
  backend/app/main.py

What changed:
1. Improved resume name detection: checks explicit Name labels, scores likely header lines,
   ignores common resume headings and technical job titles, and uses email/file name only
   as a fallback.
2. Improved email extraction and Indian mobile-number extraction. Mobile values are
   normalized to +91 XXXXXXXXXX and validated as 10-digit Indian mobile numbers.
3. When an uploaded resume matches an existing profile by file hash, email, or phone,
   TalentFlow now fills missing email/mobile fields rather than simply skipping it.
   It also refreshes a blank/generic/filename-derived candidate name when a better name
   is parsed. Existing non-empty valid email/mobile values are not overwritten.
4. Upload API response now includes an `enriched` count and `updated_fields` for skipped
   duplicate records that were enriched.

Apply:
1. Stop the TalentFlow backend.
2. Back up the existing backend/app/main.py and backend/app/resume_parser.py.
3. Extract this ZIP into the TalentFlow project root, preserving folders and overwriting
   those two files.
4. Restart the backend using the existing project startup command.
5. Re-upload the affected engineer resumes. Existing profiles will be enriched on a
   duplicate match; the system will not create duplicate candidate records.

Validation performed here:
- Python syntax compilation passed for both changed files.
- Parser smoke tests passed for explicit-name, email, and Indian mobile examples.

Important:
- This patch does not alter the database schema.
- A scanned/image-only PDF still needs OCR; this patch improves text-based PDF/DOCX/TXT
  extraction only. If a PDF has no selectable text, its parser result may remain incomplete.
- Name parsing is heuristic. Review unusual resume layouts after re-upload.
