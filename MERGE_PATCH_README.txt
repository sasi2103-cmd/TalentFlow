TalentFlow merge patch  (built on the zip TalentFlow_Code_Config_20261107_152659)
=====================================================================================

Changed files only (paths are relative to D:\TalentFlow):
  backend\app\main.py                                   backend fixes 2-9 below
  backend\app\matching_engine.py                        same results, about 12x faster
  talentflow-ui\src\app\api.ts                          Match type: new statuses, vendor fields
  talentflow-ui\src\app\pages\matches\matches.ts        new statuses, vendor tag, "Review and comment" link
  talentflow-ui\src\app\pages\requirements\requirements.ts   "Delete all" only for admins
  talentflow-ui\src\app\pages\library\library.ts        strong-match rule, summary refresh, SOW details
  talentflow-ui\src\app\pages\interview\interview.ts    score colours
  talentflow-ui\src\app\auth\submissions.ts             score colours, opens on one profile from the Matches link
  talentflow-ui\src\app\auth\vendor.ts                  vendors see SOW details
  Create_TalentFlow_Code_Config_Backup.bat              fix 1

What was fixed
  1. Backup script: pages\resumes is no longer skipped; backend\.secret_key, *.bak, *.backup,
     old .venv folders and Backup\backup-* folders are left out.
  2. "Strong match" = every mandatory skill found AND score >= 65 (was: score >= 70 only).
     Used by the summary, the saved-match summary, Library, Review, Interview colours.
  3. Summary: result is reused until a requirement, resume or match changes (button "Refresh summary"
     forces a recalculation). Matching engine is about 12x faster with identical results.
  4. Matches page: shows all 9 statuses, the vendor name, and a link to Review and comment.
     Vendor submissions now keep their score explanation.
  5. "Delete all" (requirements and candidate profiles) is administrator-only. Every bulk delete is
     written to the audit log and reports how many vendor submissions went with it.
  6. Saving a revision marks the older revision "Superseded": vendors stop seeing it, vendors cannot
     submit to it, and the summary ignores it. Every save is audited.
  7. Duplicates: Excel/CSV import now keys on Req ID + customer (same as document import). Staff and
     vendor resume uploads share one rule (file, email, phone; phone compares the last 10 digits so
     +91 / spaces / dashes cannot hide a duplicate). A vendor is told only "already registered".
  8. Vendors never receive customer names: removed from titles, descriptions and SOW text (any
     spelling, including "(Customer)" suffixes). Vendors also see the SOW details now.

Install
  1. Stop the backend and "ng serve".
  2. Put TalentFlow_merge_patch.zip in D:\TalentFlow and run the PowerShell block from the chat
     (it backs up every file it will replace into D:\TalentFlow\backup-before-merge-<time>).
  3. Delete backend\.secret_key once (it was inside earlier zips; a new one is created at start, and
     everyone just signs in again).
  4. Start with start-backend.bat and start-frontend.bat.

Rollback: copy the files from the backup-before-merge-<time> folder back over D:\TalentFlow.

Known gaps
  - pages\resumes\resumes.ts was not in the zip, so its "Delete all" button still shows to recruiters
    (the server now refuses it with a clear message). Send that file and the button can be hidden.
  - Req IDs such as REQ-BOS-001 can hint at the customer to vendors. Rename them if that matters.
