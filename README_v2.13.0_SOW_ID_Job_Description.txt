TalentFlow v2.13.0 — SOW ID and Job Description update

Changes
- Added SOW ID / Requirement ID to the manual Add Requirement form.
- Manual create now sends req_id to the backend.
- Requirements list displays the SOW / Requirement ID and a short Job Description preview.
- Requirements search now includes SOW ID and Job Description.
- Bulk Excel/CSV import accepts SOW ID, SOW Number, Requirement ID and existing Req ID headers.
- Job Description remains stored in the existing requirements.description column.

Database
The supplied backend already has idempotent startup migration support in init_db(): it adds req_id and description columns to older requirements tables when missing. No destructive migration is required. Run the backend once after installing this update.

Install
1. Back up the project folder and backend/talentflow.db.
2. Stop backend and frontend.
3. Extract this overlay at the project root, preserving folder structure.
4. Run backend as usual; init_db() adds missing columns automatically.
5. From talentflow-ui run npm install if package metadata changed, then npm run build.
6. Restart backend and frontend.

Version check
- talentflow-ui/package.json should show version 2.13.0.
- Run: npm pkg get version
- The app build version is source/package metadata; it does not auto-update itself. Change package.json and package-lock.json together for future releases.
