# TalentFlow consolidated release – 10 Nov 2026

This release is consolidated using the latest TalentFlow source provided on 9 Nov 2026, the JD/Profile Validation Stage 2.1 and Stage 2.2 updates, and selected safe fixes from the additional 10 Nov 2026 backup.

## Product decisions preserved

- TalentFlow remains the master application.
- SOW ID is the unique user-facing requirement identifier. No second Requirement ID is introduced.
- Existing internal numeric database primary keys and relationships remain in place.
- Existing Angular workflows, customer/vendor portals, requirements, resumes, matches, interviews, skill matrix and candidate evaluation are retained.
- Validation results are advisory. Missing resume evidence means "unverified", not automatic rejection.

## Consolidated changes

### JD and profile validation
- Full JD, JD + skills, and skills-only requirement support.
- Pasted customer JD text takes precedence over noisy parser fragments for that validation run.
- Mandatory, preferred, soft-skill, education and experience classification.
- Candidate contact, experience, skill evidence and gap validation.
- Validation history stored in SQLite.
- Validation route is registered in Angular navigation.

### Free local AI (Ollama)
- New `backend/app/local_ai.py`.
- Default provider mode is `auto`: try Ollama first; fall back to deterministic local rules when Ollama is not installed or unavailable.
- Recommended model: `qwen2.5:3b` for a 16 GB CPU-only laptop.
- Both AI Skill Matrix and JD/Profile Validation can use Ollama analysis.
- Candidate matching includes an explicit **Run local AI judgment** action. It sends a compact, redacted candidate/JD excerpt to Ollama, stores the assessment, and blends it 40/60 with the rule-based score; a reported critical gap caps that score at 59. It never runs automatically, changes a review status, or replaces recruiter review.
- OpenAI remains optional only if explicitly configured with `TALENTFLOW_AI_PROVIDER=openai`; no OpenAI key is required for Ollama.
- The Ollama model is not bundled in this ZIP. Install Ollama and download the model separately.

Run `setup-local-ai.ps1` after installing Ollama. It downloads `qwen2.5:3b` and saves user-level environment variables.

### Selected fixes ported from the other-laptop backup
- Admin-only authorization for bulk delete-all operations.
- Audit records for bulk deletion and reviewed requirement updates/revisions.
- Older requirement revisions are marked Superseded when a new revision is saved.
- Shared resume duplicate detection by file hash, email, and last 10 phone digits.
- Vendor portal excludes Superseded requirements and redacts customer names from descriptive text.
- Vendor duplicate-upload errors do not reveal another vendor's candidate identity.

### Matching
- ResumeJDMatching evidence-based matching adapter and aliases retained.
- Existing TalentFlow API response fields preserved.
- Mandatory-skill and experience score caps retained.
- Education is not currently part of the overall matching score unless separately configured in a future scoring revision.
- Match results now include a candidate-by-open-requirement score matrix, bulk rescoring, and CSV export; per-requirement ranked results remain available.
- The Pipeline view reports stages, vendor submissions, interviews, placements, and per-requirement averages, with CSV export. CSV text fields are guarded against spreadsheet formula injection.
- Candidate management accepts structured CSV/XLSX sheets and provides a profile drawer with saved fit results. Sheet-only profiles are labeled as lacking a resume document so their evidence can be reviewed accordingly.

## Install on Windows

1. Back up your existing `D:\TalentFlow` folder and database.
2. Stop the backend and Angular development server.
3. Extract this ZIP into a new folder first, e.g. `D:\TalentFlow_Consolidated_20261110`, to inspect it.
4. If using it as the new source, copy the consolidated `backend` and `talentflow-ui` folders into your project only after preserving your current database and uploads.
5. Backend:
   ```powershell
   cd D:\TalentFlow\backend
   .\.venv\Scripts\Activate.ps1
   $env:TALENTFLOW_AUTH = "on"
   python -m unittest discover -s tests -v
   python -m compileall -q app tests
   python -m uvicorn app.main:app --reload
   ```
6. Frontend (new PowerShell window):
   ```powershell
   cd D:\TalentFlow\talentflow-ui
   npm install
   npm start
   ```
   If your package scripts do not define `start`, use `npx ng serve`.
7. For free local AI, install Ollama from https://ollama.com/download/windows, then run `.\setup-local-ai.ps1` from the release root in a fresh PowerShell session.

## Environment settings

- Authentication enforcement defaults to ON. `TALENTFLOW_AUTH=off` is only for isolated local troubleshooting; do not use it with real candidate/customer data.
- `TALENTFLOW_AI_PROVIDER=auto` tries Ollama and falls back to local rules.
- `OLLAMA_MODEL=qwen2.5:3b`
- `OLLAMA_BASE_URL=http://127.0.0.1:11434`

No `.env`, API keys, `.secret_key`, SQLite database, candidate resume files, or Python virtual environment are included in this source package.

## Verification performed in the isolated build workspace

- Python compilation: passed.
- Unit tests: 21 passed.
- FastAPI application import and route registration: passed.
- Angular production build: not run in this isolated workspace because `node_modules` is not included. Run `npm install` and `npm run build` locally before release.
- Ollama live inference: not run because Ollama is not installed in the isolated build environment. The Ollama response parser and provider selection are unit-tested with a mocked local API response.

## Important before production

- Change all demo passwords.
- Keep `TALENTFLOW_AUTH=on`.
- Rotate the application secret; do not copy `.secret_key` from an older backup.
- Review role access, audit events, privacy and data retention.
- AI classifications must be reviewed by recruiters; they are not hiring decisions.
