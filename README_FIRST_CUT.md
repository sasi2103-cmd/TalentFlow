# TalentFlow first cut (reviewed and tested)

Built on `TalentFlow_Source_20261109_080505.zip` plus the reviewed fixes and the new interview scorecards.
Overlay it on `D:\TalentFlow`: files with the same name are replaced; `.venv`, `node_modules`, the database and any
file that is not in this package (for example `pages\resumes\resumes.ts`) are left alone.

## What is in it
| Area | Content |
|---|---|
| Roles and login | Admin, recruiter, vendor and candidate sign-in; vendor workspace; recruiter Review page with comments and statuses; admin console with audit log and vendor performance |
| Matching | ChatGPT's explainable engine, now about 12x faster with identical results. Strong match = every mandatory skill found and score 65 or more |
| Requirements | Excel/CSV import, SOW/JD document import with duplicate and revision handling. Older revisions become Superseded |
| Skill matrix | ChatGPT's router, fixed so the recruiter's own skill lists always become matrix rows |
| Interview | Question generator with model answers, and NEW saved scorecards (drafts, locked final rounds, notes, printable page) |
| Reports | Summary tab (cached), Streamlit reports app |
| Tools | `Create_TalentFlow_Minimal_Zip.bat` (packs only needed files and warns about missing ones); `backend\offline_tests` |

## New in this cut: interview scorecards
* Interview page: pick a requirement and a candidate, rate each question 0/1/2, add notes, then **Save draft** or
  **Finalise scorecard**. A final scorecard is locked; another interview is a new round.
* Opening a saved scorecard shows exactly the questions that were asked, even if the question bank changes later.
* Finalising adds an internal comment to the profile on the Review page; the Review page lists the scorecards.
* The "Interviews" counter in the sidebar now counts final scorecards (it was always 0).
* Staff only. Vendors cannot see scorecards. Only the interviewer or an admin can edit a draft.

## Review findings
Fixed in this cut: backup script dropped `pages\resumes` and included the login secret; "strong match" ignored the
mandatory-skill rule; slow summary; Matches page did not know the 9 statuses or vendor submissions; "Delete all" open to
recruiters; old revisions stayed open to vendors; duplicate rules differed between Excel import, staff upload and vendor
upload (and the +91 phone check did not work); vendors could see customer names; skill matrix dropped any skill outside
its built-in catalog; duplicated Candidate Evaluation menu item.

Still open:
1. `talentflow-ui\src\app\pages\resumes\resumes.ts` is not in any recent zip. The app cannot build on a new machine
   without it, and its "Delete all" button is not yet hidden from recruiters (the server already refuses it).
2. Three different numbers exist per candidate (Match score, Skill evaluation 0-5, interview percent). Label them
   clearly on screen.
3. `.doc` import uses Microsoft Word through `pywin32` on the same computer; without Word use `.docx` or PDF.
4. If `OPENAI_API_KEY` is set, skill-matrix analysis sends the requirement text to OpenAI.
5. `streamlit_reports` has no login (it listens on 127.0.0.1 only and opens the database read-only).
6. Req IDs such as `REQ-BOS-001` can hint at the customer to vendors.
7. Skill-matrix approvals are kept in the skill matrix's own audit table, not the main audit log.

## Test results
| Check | Result |
|---|---|
| Backend: login, roles, lockout, access policy | 70 checks passed |
| Backend: merge fixes (strong rule, cache, revisions, duplicates, vendor privacy, delete rules) | 47 passed |
| Backend: vendor workflow, comments, audit, upgrade from an old database | 52 passed |
| Backend: skill-matrix router | 14 passed |
| Backend: interview scorecards | 30 passed |
| Requirement import, summary, interview generator (115 requirements x 2 resumes) | passed |
| Matching engine: optimized vs original | 5,980 of 5,980 identical results; 17.5 s to 1.4 s |
| ChatGPT's engine unit tests | 2 of 2 passed |
| Frontend: strict type-check of the auth, vendor, review, library and interview pages | passed |
| Frontend: 16 templates structurally balanced; syntax of every page; 37 imports | passed, 1 unresolved import (`resumes.ts`, item 1) |

Not verified: a real Angular build, a real FastAPI server (the tests use stand-ins), a real browser, and the Windows
PowerShell scripts (they could not be run here).

## Run the backend tests yourself
From `D:\TalentFlow\backend`:  `python offline_tests\run_offline_tests.py`
It copies `app` into a temporary folder, runs every suite in a fresh database there, then deletes the folder.
Your real `talentflow.db` is never opened.

## Install
1. Stop the backend and `ng serve`.
2. Put the zip in `D:\TalentFlow` and run the PowerShell block from the chat (it backs up every file it replaces).
3. Start with `start-backend.bat` and `start-frontend.bat`, then run `Create_TalentFlow_Minimal_Zip.bat -ListOnly`
   to see whether any required file is missing.
