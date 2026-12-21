
from pathlib import Path
import csv
import traceback

from app.sow_parser import parse_sow_document

SOW_FOLDER = Path(
    r"D:\TalentFlow_Review\TalentFlow_Review_20261220_163015\Actual Data\SOWs"
)

OUTPUT_CSV = Path(
    r"D:\TalentFlow_Stage1_4_7_AllSOWs_Report.csv"
)

files = sorted(
    f for f in SOW_FOLDER.iterdir()
    if f.is_file() and f.suffix.lower() in {".doc", ".docx", ".pdf"}
)

results = []

print("=" * 75)
print("TALENTFLOW STAGE 1.4.7 - ACTUAL SOW CORPUS TEST")
print("=" * 75)
print(f"Documents found: {len(files)}")

for index, file in enumerate(files, start=1):
    print(f"\n[{index}/{len(files)}] Processing: {file.name}")

    row = {
        "filename": file.name,
        "status": "PASS",
        "error": "",
    }

    try:
        result = parse_sow_document(file.name, file.read_bytes())

        for field in [
            "req_id",
            "title",
            "skills",
            "desirable_skills",
            "experience_years",
            "max_experience_years",
            "location",
            "openings",
            "description",
            "responsibilities",
            "confidence",
            "missing_fields",
        ]:
            value = result.get(field, "")
            if isinstance(value, list):
                value = "; ".join(str(x) for x in value)
            row[field] = value

        # Basic output checks
        if not row.get("title"):
            row["status"] = "REVIEW"
        if not row.get("req_id"):
            row["status"] = "REVIEW"
        if not row.get("skills"):
            row["status"] = "REVIEW"
        if not row.get("description"):
            row["status"] = "REVIEW"
        if not row.get("responsibilities"):
            row["status"] = "REVIEW"

        print(f"  Status       : {row['status']}")
        print(f"  Requirement  : {row.get('req_id', '')}")
        print(f"  Title        : {row.get('title', '')}")
        print(f"  Mandatory    : {len(str(row.get('skills', '')).split(',')) if row.get('skills') else 0} entries")
        print(f"  Desirable    : {len(str(row.get('desirable_skills', '')).split(',')) if row.get('desirable_skills') else 0} entries")
        print(f"  Experience   : {row.get('experience_years', '')} - {row.get('max_experience_years', '')}")
        print(f"  Location     : {row.get('location', '')}")
        print(f"  Openings     : {row.get('openings', '')}")

    except Exception as exc:
        row["status"] = "ERROR"
        row["error"] = str(exc)
        print(f"  ERROR: {exc}")

    results.append(row)

# Write complete extraction report
fieldnames = [
    "filename", "status", "error",
    "req_id", "title", "skills", "desirable_skills",
    "experience_years", "max_experience_years",
    "location", "openings", "description",
    "responsibilities", "confidence", "missing_fields",
]

with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as csvfile:
    writer = csv.DictWriter(csvfile, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(results)

passed = sum(r["status"] == "PASS" for r in results)
review = sum(r["status"] == "REVIEW" for r in results)
errors = sum(r["status"] == "ERROR" for r in results)

print("\n" + "=" * 75)
print("FINAL TEST SUMMARY")
print("=" * 75)
print(f"Documents found       : {len(files)}")
print(f"Passed basic checks   : {passed}")
print(f"Need manual review    : {review}")
print(f"Parser errors         : {errors}")
print(f"CSV report            : {OUTPUT_CSV}")
print("=" * 75)
