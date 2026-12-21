# TalentFlow – ResumeJDMatching Matching Engine Integration (Stage 1)

## What changed

This is an overlay update for the existing TalentFlow project. It integrates the evidence-based matching core from ResumeJDMatching into TalentFlow's existing `score_advanced_match()` interface.

### Files

- `backend/app/matching_engine.py` – TalentFlow compatibility adapter; the previous implementation remains available as `score_legacy_match()` for rollback/comparison.
- `backend/app/resumejd_matching_core.py` – copied and adapted ResumeJDMatching evidence-based scorer.
- `backend/app/priority_labels.py` – priority-label normalization used by the ResumeJDMatching scorer.
- `backend/tests/test_matching_engine.py` – updated expectations for the expanded matched-skill output.
- `backend/tests/test_resumejd_matching_integration.py` – new integration/regression tests.

## Compatibility and design

- Existing TalentFlow API endpoints continue calling `score_match()` / `score_advanced_match()`.
- Existing output keys used by the Angular Match page are retained: `score`, `skill_score`, `exp_score`, `loc_score`, `matched`, `missing`, `desirable_matched`, `desirable_missing`, `must_have_pass`, `weights`, `factor_scores`, `skill_evidence`, and `recommendations`.
- No database schema migration is included.
- Existing SOW ID remains the unique requirement identifier. No separate Requirement ID is added.
- TalentFlow customer, vendor, user, candidate, interview, and pipeline features are not replaced.
- AI semantic evaluation is not yet activated in this stage; it is a later, separately tested integration.

## Matching behavior

- Explicit `skills` field is treated as mandatory skills, matching TalentFlow's current form meaning.
- `desirable_skills` is treated as preferred skills.
- The integrated scorer uses ResumeJDMatching's active-component weighted score and eligibility gates.
- Mandatory coverage below 50% caps the score at 49.9; coverage below 75% caps it at 69.9.
- Candidate experience below the JD minimum caps the score at 59.9.
- Missing candidate experience is treated as unknown, not as zero years.
- A requirement with no extractable skill criteria is capped at 49.9 to avoid misleading high scores.
- Location is only scored when explicit evidence is available in the resume text. TalentFlow's current resume table has no structured candidate-location field.
- Skill aliases from both projects are combined, including AUTOSAR BSW, CAN FD, UDS, CANoe, CANalyzer, CAPL, DoIP, J1939, dSPACE, Yocto, FreeRTOS, Bootloader, STM32 and nRF52 variants.

## Apply on Windows

1. Stop TalentFlow.
2. Extract this ZIP into the existing `D:\TalentFlow` project root, preserving the `backend\app` and `backend\tests` folders. Allow overwrite only for the included matching engine and test file.
3. Open PowerShell:

   ```powershell
   cd D:\TalentFlow\backend
   .\.venv\Scripts\Activate.ps1
   python -m unittest discover -s tests -v
   python -m compileall -q app tests
   ```

   If your virtual environment has another name, activate that environment instead.
4. Start TalentFlow using your normal startup script.
5. Open one SOW requirement and run matching against a small, known set of test resumes first.
6. Review matched skills, missing skills, mandatory gate, score breakdown, and recruiter guidance before using the results operationally.

## Rollback

Restore the backed-up versions of `backend\app\matching_engine.py`. Remove the two new modules `backend\app\resumejd_matching_core.py` and `backend\app\priority_labels.py` if you want to return fully to the previous implementation. Restore the previous test file if desired.

## Test results in the integration workspace

- TalentFlow matching and integration tests: 9 passed.
- ResumeJDMatching matching + matching-quality tests: 18 passed.
- TalentFlow backend Python compilation: passed.
- TalentFlow backend application import: passed in the isolated review workspace.

These are focused unit/static checks. A live end-to-end browser test against the user's Windows database and uploaded candidate files is still required.
