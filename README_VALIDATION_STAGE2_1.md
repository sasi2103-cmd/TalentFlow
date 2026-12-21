# TalentFlow JD/Profile Validation — Stage 2.1 (JD classification correction)

## Why this patch
The first validation screen treated noisy extracted fragments such as `C++ prog - 9 +` as complete skills. It could also use a stale numeric value (for example 9) as minimum experience even when the actual JD did not state a minimum. This patch adds a full-JD text input and explicit classification.

## What changes
- Adds an optional **Paste full customer JD / skills text** box to the validation page.
- The supplied text is used for that validation run only; it does not overwrite the saved SOW or requirement row.
- Separates mandatory technical skills, preferred/added-advantage skills, soft skills, education and explicitly stated experience.
- Does not treat the job title as a skill.
- If full JD text is supplied and it contains no explicit minimum-years statement, stale parser experience is ignored for that run.
- Supports skills-only requirements such as `ADAS, Embedded C, AUTOSAR` without requiring a narrative JD.
- Matching uses the classified mandatory/preferred lists and existing evidence-based matcher.
- Missing resume mentions remain **unverified**, not an automatic rejection.
- No database schema migration; existing SOW ID and internal relational IDs are unchanged.

## Classification for the supplied ADAS JD example

Mandatory skills (atomic evidence checks):
- C++11 coding; ADAS development
- NCAP; ISO 26262; UNECE R79; UNECE R152; UNECE R157
- Behavior prediction; potential object selection; predictive modeling; criticality assessment
- Python scripting
- C++ templates; C++ inheritance; STL; C++ containers; lambda functions; exception handling; memory management
- Data structures; algorithms

Preferred / added advantage:
- GitHub; Google Test; JIRA; Bitbucket; MATLAB scripting; Design patterns

Separate non-scoring attributes:
- Soft skills: communication, analytical skills, independent working
- Education: B.E. in E&C
- Minimum experience: not specified in the supplied text

The extraction is deterministic and explainable. It only classifies the listed concepts when their wording is present in the JD text. Recruiters should still review the extracted classification.

## Apply on Windows
1. Stop backend and Angular dev server.
2. Keep your current backup.
3. Extract this ZIP into `D:\TalentFlow`, preserving folders and overwriting matching files.
4. Backend:

```powershell
cd D:\TalentFlow\backend
.\.venv\Scripts\Activate.ps1
$env:TALENTFLOW_AUTH = "on"
python -m unittest discover -s tests -v
python -m compileall -q app tests
python -m uvicorn app.main:app --reload
```

5. Start Angular in a second PowerShell window using your usual command.
6. Open **Talent → JD & Profile Validation**.
7. Select SOW `SOW_JD_6520_2026_9823` and the candidate.
8. Paste the complete customer JD text into the new textarea and run validation.
9. Check that the mandatory/preferred/soft skill groups and candidate evidence reflect the JD.

If the user does not paste full JD text, the page continues to validate the structured fields already stored in TalentFlow. For skills-only requirements, configure the actual customer skills in the SOW mandatory skills field; no narrative JD is required.

## Validation behavior / data handling
- The pasted text is sent to `POST /api/validation/run-pair` as `jd_text`.
- It is used in memory for classification and matching; the raw pasted text is not saved to the SOW table or validation history. The structured result and evidence summary are saved in `validation_runs`.
- Because the raw text is not persisted, paste it again for a future validation run unless you separately save it in the SOW's Job Description field.
- No third-party LLM/API is called.

## Tests run in the isolated workspace
- `python -m unittest discover -s tests -v`: 15 passed.
- `python -m compileall -q app tests`: passed.
- FastAPI import and validation route registration: passed (4 validation routes found).
- A sample ADAS JD fixture was run through the classifier and profile matcher.
- Angular production build was not run in this environment because `node_modules` is not present. Run the local frontend build and report any TypeScript/template errors.
