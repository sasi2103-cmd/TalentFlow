import json
import sqlite3
import time

from app.local_ai import (
    analyze_jd_with_ollama,
    ollama_model,
    get_last_ai_error,
)

db = sqlite3.connect("talentflow.db")
db.row_factory = sqlite3.Row

# Use the existing Axiado System Level Verification requirement.
row = db.execute("""
    SELECT id, req_id, title, customer, skills, description,
           desirable_skills, responsibilities
    FROM requirements
    WHERE req_id = 'SOW_002'
    LIMIT 1
""").fetchone()

if not row:
    raise SystemExit("SOW_002 was not found. No changes were made.")

parts = []
for field in (
    "title", "skills", "description",
    "desirable_skills", "responsibilities"
):
    value = row[field]
    if value and str(value).strip():
        parts.append(f"{field.replace('_', ' ').title()}:\n{value}")

jd_text = "\n\n".join(parts)

print("Requirement ID:", row["id"])
print("SOW Reference:", row["req_id"])
print("Title:", row["title"])
print("Customer:", row["customer"])
print("JD text length:", len(jd_text))
print("Ollama model:", ollama_model())
print("\nStarting actual AI extraction...")

start = time.time()
result = analyze_jd_with_ollama(jd_text, timeout=150)
elapsed = round(time.time() - start, 2)

print("\n===== TEST RESULT =====")
print("Elapsed seconds:", elapsed)
print("AI error:", get_last_ai_error())

if result is None:
    print("STATUS: FAILED")
else:
    print("STATUS:", result.get("analysis_status"))
    print("Provider:", result.get("provider"))
    print("Model:", result.get("model"))
    print("Domain:", result.get("domain"))
    print("Total skills:", len(result.get("skills", [])))
    print("Mandatory:", len(result.get("mandatory_skills", [])))
    print("Desirable:", len(result.get("desirable_skills", [])))
    print("Unclassified:", len(result.get("unclassified_skills", [])))
    print("\n===== EXTRACTED SKILLS =====")
    print(json.dumps(result.get("skills", []), indent=2, ensure_ascii=False))
    print("\n===== ANALYSIS NOTES =====")
    print(json.dumps(result.get("notes", []), indent=2, ensure_ascii=False))

db.close()
