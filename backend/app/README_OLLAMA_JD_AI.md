# TalentFlow – corrected Ollama JD analysis integration

## What changes
- Keeps the existing FastAPI routes, SQLite schema, matching workflow and semantic_judge.py.
- Uses the complete parsed JD sections (not only the often-empty description field) during DOCX/PDF parsing.
- Increases skill capacity to 32 so individual protocols/tools are less likely to be dropped.
- Explicitly distinguishes required/responsibility sections from preferred/desirable sections.
- Corrects preferred-section items that the model accidentally promotes to Mandatory when their evidence is inside a preferred section.
- Checks that evidence text exists in the original JD; unverifiable evidence is cleared and noted.
- Exposes the actual Ollama error on fallback.
- Does not make autonomous candidate decisions. Recruiter review remains required.

## Install on Laptop 2
1. Extract this ZIP.
2. Open PowerShell and run: `cd D:\TalentFlow`
3. Stop the running backend with Ctrl+C.
4. Run: `powershell -ExecutionPolicy Bypass -File .\install_ollama_jd_ai.ps1` (run from the extracted package folder; alternatively give the full path to the script).
5. Start backend: `cd D:\TalentFlow\backend` then `python -m uvicorn app.main:app --reload`
6. Open `http://127.0.0.1:8000/api/ai/status`.
7. Re-test both JDs using Swagger `POST /api/requirements/parse-document`.

## Offline tests
From the extracted package folder: `python -m unittest -v test_local_ai.py`

## Safety
The installer first backs up `backend\app\main.py` and `backend\app\local_ai.py` to `D:\TalentFlow\backups\...`. It does not touch `talentflow.db`, resumes, requirements, matches, frontend files or semantic_judge.py. If anything goes wrong, stop the backend and copy those two backup files back.

Note: Ollama model outputs are probabilistic. This update improves section handling and evidence validation, but recruiter approval remains necessary.
