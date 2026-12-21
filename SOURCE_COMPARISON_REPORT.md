# Source comparison – additional laptop backup (10 Nov 2026)

## Executive conclusion

The 10 Nov archive is a separate TalentFlow branch, not a complete superset of the 9 Nov TalentFlow master. It contains useful fixes, but it must not replace the current master wholesale.

## Key differences

| Area | 10 Nov additional backup | 9 Nov master + Stage 2 validation | Decision |
|---|---|---|---|
| SOW ID handling | Import aliases are reduced to `req_id` / `requirement_id`; SOW column aliases are lost | Preserves SOW ID aliases and current user-facing SOW ID | Keep master SOW handling |
| Requirement editing | `RequirementUpdate` removes SOW ID and description updates | Retains existing requirement update contract | Keep master |
| Skill Matrix | Router registration is removed | AI Skill Matrix is present | Keep master |
| JD/Profile Validation | Not present | Validation endpoints, history and Angular page | Keep master |
| Matching engine | Cached rule-based matcher | ResumeJDMatching evidence matcher adapter and compatibility output | Keep master |
| Requirements UI | Removes SOW ID field and drag/drop uploads | Keeps SOW ID and drag/drop workflows | Keep master |
| Match UI | Adds additional pipeline statuses, vendor label, review link | Earlier UI has fewer status choices | Ported selected updates |
| Duplicate resumes | Last-ten-digit phone comparison and common helper | Earlier duplicate handling did not normalize country-code variants consistently | Ported |
| Bulk delete | Admin-only delete-all and audit | Earlier endpoint lacked server-side admin guard | Ported |
| Requirement revisions | Marks old revisions Superseded and audits | Earlier save flow did not supersede/audit consistently | Ported |
| Vendor privacy | Redacts customer names and hides superseded SOWs | Earlier vendor endpoint did not apply these protections | Ported |

## What was deliberately not copied

- The alternate backup's `main.py` was not used wholesale because it drops the SOW import aliases, requirement description update contract, and Skill Matrix router registration.
- Its `matching_engine.py` was not used because it would replace the already-tested ResumeJDMatching integration.
- Its `requirements.ts` and `vendor.ts` were not copied wholesale because they remove SOW ID presentation and drag-and-drop interactions.
- Its older `frontend/src` and root `app/` duplicate source trees were excluded. `talentflow-ui/` is the Angular application included in this release.
- Its demo database and `.secret_key` were excluded.

## Additional improvements included in this consolidated build

- Free local Ollama provider (`qwen2.5:3b`) for JD skill analysis.
- Automatic fallback to deterministic local rules when Ollama is not installed or unavailable.
- AI output normalized into mandatory/preferred skill classifications with evidence, confidence and model metadata.
- JD/Profile Validation uses Ollama classifications when the local model is available.
- Validation UI reports whether the result came from Ollama AI or local rules.
- Added mocked Ollama tests; live inference remains to be tested on the user's Windows laptop.

## Important

SOW ID remains the single user-facing requirement identifier. The database's internal numeric primary keys are retained for joins and foreign-key relationships.
