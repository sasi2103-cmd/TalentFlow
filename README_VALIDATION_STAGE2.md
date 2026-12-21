# TalentFlow JD + Candidate Profile Validation — Stage 2

## What this update adds

- Automatic, deterministic JD validation for completeness, experience-range consistency, mandatory/preferred skill classification conflicts, and ambiguous/missing fields.
- Candidate profile validation for name/email/phone extraction, resume text quality, experience extraction, and evidence against the selected SOW.
- Pair workflow: one selected SOW and one candidate profile are validated together; the existing evidence-based TalentFlow/ResumeJDMatching scorer supplies the match score and skill evidence.
- Validation history is stored in a new additive SQLite table `validation_runs`. Existing requirements, resumes, matches, user accounts and their IDs are not rewritten.
- New Angular page at `/validation`, linked from Talent > JD & Profile Validation.
- Validation actions are written to the existing audit log.

## Important behavior

- SOW ID remains the only user-facing requirement identifier. The existing internal integer `requirements.id` remains as the relational primary key.
- Mandatory skills are taken from the existing `requirements.skills` field; preferred skills are taken from `requirements.desirable_skills`.
- Skills mentioned in free-text JD content are not silently promoted to mandatory or preferred. The validator reports a consistency warning when the structured fields do not reflect explicit priority language.
- Missing resume evidence is marked unverified / needs review, not as proof that the candidate lacks a skill. No automatic candidate rejection occurs.
- This release uses deterministic local rules and the existing local evidence matcher. It does not call OpenAI or any external AI API.
- Validation is initiated from the new page by selecting a SOW and candidate and clicking **Run JD + Profile Validation**. Results are saved as a history record.

## Files in this overlay

Backend:
- `backend/app/main.py` — additive validation table and API endpoints; retains Stage 1 matching integration.
- `backend/app/validation_engine.py` — JD and candidate validation rules.
- `backend/app/matching_engine.py`, `backend/app/resumejd_matching_core.py`, `backend/app/priority_labels.py` — Stage 1 matching integration files retained for a consistent overlay.
- `backend/tests/test_validation_engine.py` — new validation tests.
- `backend/tests/test_matching_engine.py`
- `backend/tests/test_resumejd_matching_integration.py`

Frontend:
- `talentflow-ui/src/app/app.routes.ts`
- `talentflow-ui/src/app/app.ts`
- `talentflow-ui/src/app/pages/validation/validation.ts`

## Apply on Windows

1. Stop the TalentFlow backend and Angular frontend.
2. Confirm your latest backup exists.
3. Extract this ZIP into `D:\TalentFlow`, preserving the folder structure and allowing the included files to overwrite their matching source files.
4. Start backend from PowerShell:

```powershell
cd D:\TalentFlow\backend
.\.venv\Scripts\Activate.ps1
$env:TALENTFLOW_AUTH = "on"
python -m unittest discover -s tests -v
python -m compileall -q app tests
python -m uvicorn app.main:app --reload
```

5. In another PowerShell window, start the Angular frontend using your normal command (usually `npm start` from `D:\TalentFlow\talentflow-ui`).
6. Sign in as Admin or Recruiter. Open **Talent → JD & Profile Validation**.
7. Select one SOW and one candidate profile, then click **Run JD + Profile Validation**.

## API endpoints

- `POST /api/validation/requirements/{requirement_id}/run`
- `POST /api/validation/resumes/{resume_id}/run?requirement_id={requirement_id}`
- `POST /api/validation/run-pair` with JSON `{ "requirement_id": 1, "resume_id": 1 }`
- `GET /api/validation/history?requirement_id=1&resume_id=1`

## Verification performed in the isolated integration workspace

- Python compileall: passed.
- Matching engine tests: 2 passed.
- ResumeJDMatching integration tests: 7 passed.
- JD/profile validation tests: 4 passed.
- FastAPI import and validation route registration: passed.
- Angular production build was not run because `node_modules` was not present in the isolated workspace. Run the frontend build locally and report any TypeScript/template errors.

## Release scope / known limits

This is an incremental validation release, not an external LLM semantic-review integration. It checks extracted text and structured evidence; it cannot establish that a candidate truly possesses a skill. Scanned/image-only resumes still need OCR before reliable text validation. Location remains dependent on resume text because the existing resumes schema does not contain a dedicated structured location field. Recruiter review and technical interviews remain required.
