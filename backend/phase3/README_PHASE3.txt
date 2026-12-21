# TalentFlow Phase 3 – domain-agnostic JD/SOW extraction

## What changed
- Replaces the fixed skill whitelist in `local_ai.py` with open-vocabulary Ollama extraction.
- Requires each skill to have an exact source excerpt containing the skill name.
- Classifies skills using the source section and explicit Mandatory/Preferred wording; uncertain items remain `Unclassified` for recruiter review.
- Keeps separate skill records, categories, source evidence and per-skill experience hints in `analysis_json`.
- Removes whitelist-derived parser skills; parser hints no longer constrain new domains.
- Does not invent one opening when the source does not state a count.
- Reuses a validated `analysis_json` at save time, so parse → review → save does not call Ollama again.
- Preserves existing database, routes, authentication settings and matching code.

## Important limitation
This package has been syntax-checked and tested with deterministic validation fixtures. A live Ollama call and a live upload against your Windows database have NOT been run here. Do not overwrite your working files until the backup and test steps below are completed.

## Install on Laptop 2 (PowerShell)
1. Stop the running Uvicorn process with Ctrl+C.
2. Back up the three existing files and database before replacing anything.
3. Copy `main.py`, `sow_parser.py`, `local_ai.py` into `D:\TalentFlow\backend\app\`.
4. Run `python -m py_compile app\main.py app\sow_parser.py app\local_ai.py`.
5. Start `python -m uvicorn app.main:app --reload`.

Do not delete or recreate `talentflow.db`.

## Validation status
- Syntax compilation passed for all three files.
- All 13 supplied DOCX files passed parser smoke tests.
- A mocked open-vocabulary skill validation fixture passed.
- Live Ollama, Swagger, database persistence and matching regression remain to be tested on Laptop 2. See `TEST_REPORT.txt` and `parser_regression_results.json`.
