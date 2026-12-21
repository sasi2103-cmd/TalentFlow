from pathlib import Path
import csv
import json
import zipfile
import re

from app.sow_parser import parse_sow_document, _extract_text

SOW_FOLDER = Path(
    r"D:\TalentFlow_Review\TalentFlow_Review_20261220_163015\Actual Data\SOWs"
)
REPORT_CSV = Path(r"D:\TalentFlow_Stage1_4_7_AllSOWs_Report.csv")
OUTPUT_DIR = Path(r"D:\TalentFlow_Stage1_4_8_ReviewPack")
ZIP_PATH = Path(r"D:\TalentFlow_Stage1_4_8_ReviewPack.zip")

if not REPORT_CSV.exists():
    raise FileNotFoundError(f"Stage 1.4.7 report not found: {REPORT_CSV}")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

with REPORT_CSV.open("r", encoding="utf-8-sig", newline="") as f:
    report_rows = list(csv.DictReader(f))

# Include REVIEW rows plus PASS rows with material warning signs:
# missing fields, zero experience, missing location, or likely location codes.
selected = []
for row in report_rows:
    loc = (row.get("location") or "").strip()
    min_exp = (row.get("experience_years") or "").strip()
    max_exp = (row.get("max_experience_years") or "").strip()
    missing = (row.get("missing_fields") or "").strip()

    suspicious_location = (
        not loc
        or bool(re.match(r"^\d", loc))
        or loc.upper() in {"BAN", "COB", "CHIL", "BGSW"}
    )
    suspicious_experience = (
        min_exp in {"", "0"} or max_exp in {"", "0"}
    )

    if (
        row.get("status", "").upper() == "REVIEW"
        or missing
        or suspicious_location
        or suspicious_experience
    ):
        selected.append(row)

manifest = []
for index, row in enumerate(selected, start=1):
    filename = row["filename"]
    source = SOW_FOLDER / filename
    item = {
        "filename": filename,
        "status": row.get("status", ""),
        "req_id": row.get("req_id", ""),
        "title": row.get("title", ""),
        "missing_fields": row.get("missing_fields", ""),
        "location": row.get("location", ""),
        "experience_years": row.get("experience_years", ""),
        "max_experience_years": row.get("max_experience_years", ""),
    }

    if not source.exists():
        item["extraction_error"] = "Source file not found"
        manifest.append(item)
        continue

    try:
        content = source.read_bytes()
        raw_text = _extract_text(filename, content)
        parsed = parse_sow_document(filename, content)

        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", source.stem)[:90]
        text_path = OUTPUT_DIR / f"{index:02d}_{safe_stem}.txt"
        json_path = OUTPUT_DIR / f"{index:02d}_{safe_stem}_parsed.json"

        text_path.write_text(raw_text, encoding="utf-8")
        json_path.write_text(
            json.dumps(parsed, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )

        item["extracted_text_file"] = text_path.name
        item["parsed_json_file"] = json_path.name
        item["extracted_characters"] = len(raw_text)
    except Exception as exc:
        item["extraction_error"] = str(exc)

    manifest.append(item)

manifest_path = OUTPUT_DIR / "manifest.json"
manifest_path.write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2),
    encoding="utf-8",
)

readme = f"""TalentFlow Stage 1.4.7 review pack

Documents included: {len(selected)}
This pack contains extracted text and parser output for review candidates.
It does not contain original SOW files and does not modify the database.

Review the TXT files against the corresponding parsed JSON files.
"""
(OUTPUT_DIR / "README.txt").write_text(readme, encoding="utf-8")

if ZIP_PATH.exists():
    ZIP_PATH.unlink()

with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
    for path in OUTPUT_DIR.iterdir():
        if path.is_file():
            zf.write(path, arcname=path.name)

print("STAGE 1.4.7 REVIEW PACK CREATED")
print(f"Report rows              : {len(report_rows)}")
print(f"Documents selected       : {len(selected)}")
print(f"Review folder             : {OUTPUT_DIR}")
print(f"ZIP file                  : {ZIP_PATH}")
print("\nSelected documents:")
for item in manifest:
    print(f"- {item['filename']} | {item.get('extraction_error', 'text extracted')}")
