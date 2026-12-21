TALENTFLOW - DRAG & DROP + REQUIREMENT ID / CUSTOMER JD UPDATE
Based on: TalentFlow_Code_Config_20261109_180351(1).zip (v2.13.0 source)

WHAT THIS PATCH CHANGES
1. Requirements page:
   - Adds real drag-and-drop support for Excel (.xlsx) and CSV bulk requirement files.
   - Adds real drag-and-drop support for multiple customer SOW/JD files (PDF, DOCX, DOC).
   - Keeps the existing browse/select file controls.
2. Candidate Profiles page:
   - Adds the missing Resumes component referenced by app.routes.ts in the supplied ZIP.
   - Supports drag-and-drop and browse selection for multiple PDF, DOC, DOCX and TXT resumes.
   - Displays candidate name, email, phone, experience, filename and upload date.
   - Supports search, delete and bulk delete.
3. Vendor portal:
   - Adds drag-and-drop profile upload while retaining browse selection.
4. Requirement API/backend:
   - Keeps req_id (SOW ID / Requirement ID) and description (customer Job Description) as separate persisted fields.
   - Backend startup already has idempotent NEW_REQ_COLS migration for both fields; existing records are preserved.
   - Adds PATCH support for updating customer, req_id and description.
   - Bulk Excel/CSV import now checks duplicate SOW/Requirement IDs within the same customer rather than globally.

INSTALLATION
1. Stop the TalentFlow backend and frontend.
2. Take a backup of your current project folder and database file:
      backend\talentflow.db
   (If your database is stored elsewhere, back up the actual file used by DB_PATH in backend\app\main.py.)
3. Extract this ZIP into the TalentFlow project root, preserving the folder structure. Allow replacement of the listed files.
4. Start the backend normally. On startup, main.py checks and adds missing requirements.req_id and requirements.description columns automatically.
5. Optional manual DB migration, if required:
      cd backend
      python migrate_sow_id_job_description.py
   This script is idempotent and does not delete existing data.
6. Build/start the Angular frontend from talentflow-ui:
      npm install
      npm run build
      npm start

EXCEL / CSV COLUMN HEADERS
Use the existing bulk-upload template. Supported fields include:
customer, req_id (SOW ID / Requirement ID), title (Job Title), skills,
description (Job Description), experience_years, max_experience_years,
location, openings, priority, status, education, notice_period,
posted_date, hiring_manager, desirable_skills.

DRAG & DROP
- Drop one Excel/CSV file into Requirements > Bulk upload.
- Drop multiple PDF/DOCX/DOC files into Requirements > Import customer SOW/JD document.
- Drop multiple PDF/DOC/DOCX/TXT files into Candidate Profiles.
- Vendor users can drop multiple profile files into Vendor > Upload candidate profiles.

VALIDATION PERFORMED
- Python syntax compilation: passed for backend/app/main.py and migration script.
- TypeScript transpile/syntax checks: passed for api.ts, requirements.ts, resumes.ts and vendor.ts.
- Full Angular production build was not run in this environment because npm ci --offline could not obtain a missing package from the npm cache (zod-to-json-schema). Run npm install/npm run build on your development PC to complete the full Angular build check.

IMPORTANT
- The provided source ZIP did not include talentflow-ui/src/app/pages/resumes/resumes.ts even though app.routes.ts imports it. This patch supplies that missing component.
- Keep the database backup until you verify candidate profiles and requirements after restart.
