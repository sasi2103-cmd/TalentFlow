# TalentFlow Stage 1.4.5 installer
$ErrorActionPreference = "Stop"
$Backend = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $Backend) { $Backend = (Get-Location).Path }
$Parser = Join-Path $Backend "app\sow_parser.py"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Parser)) { throw "Parser not found: $Parser" }
if (-not (Test-Path $Python)) { throw "Virtual environment Python not found: $Python" }

$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupDir = Join-Path "D:\TalentFlow_Backups" "Stage1_4_5_$Stamp"
New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
Copy-Item $Parser (Join-Path $BackupDir "sow_parser.py") -Force
Write-Host "Parser backup created: $BackupDir" -ForegroundColor Cyan

$Patcher = @'
from pathlib import Path
import re, sys, py_compile

parser = Path(sys.argv[1])
source = parser.read_text(encoding="utf-8")

def replace_function(src, name, replacement):
    pattern = re.compile(rf"(?ms)^def {re.escape(name)}\([^\n]*?\).*?:\n.*?(?=^def |\Z)")
    matches = list(pattern.finditer(src))
    if len(matches) != 1:
        raise RuntimeError(f"Expected exactly one {name} function; found {len(matches)}")
    return src[:matches[0].start()] + replacement.strip() + "\n\n" + src[matches[0].end():]

filename_sow = r"""
def _filename_sow(filename: str) -> str:
    stem = Path(filename).stem
    m = re.match(r"^\s*(\d{4,})(?=$|[_\-\s.])", stem)
    if m:
        return m.group(1)
    m = re.search(r"(SOW[_ -]?JD[_ -]?\d{3,}[_ -]?\d{4}[_ -]?\d+)", Path(filename).name, re.I)
    if m:
        return re.sub(r"[ -]+", "_", m.group(1)).upper()
    m = re.search(r"(SOW[_ -]?\d[\w-]*)", stem, re.I)
    return re.sub(r"[ -]+", "_", m.group(1)).upper() if m else ""
"""

role_title = r"""
def _role_title(text: str, filename: str) -> str:
    generic = {"skill set", "skills", "requirements", "description", "role",
               "position", "job description", "expected skill set"}
    def valid(value):
        value = _clean(value)
        if not value or len(value) > 150 or value.casefold().strip(" :.-") in generic:
            return ""
        if re.match(r"^(location|business model|experience|good to have|expected skill set)\b", value, re.I):
            return ""
        return value

    lines = _lines(text)
    for i, line in enumerate(lines):
        m = re.match(r"^(?:Job\s+Title|Position|Role)\s*:\s*(.+)$", line, re.I)
        if m:
            candidate = valid(m.group(1))
            if candidate:
                return candidate
        if re.match(r"^(?:Job\s+Title|Position|Role)\s*:\s*$", line, re.I) and i + 1 < len(lines):
            candidate = valid(lines[i + 1])
            if candidate and re.search(r"Engineer|Developer|Architect|Manager|Analyst|Technician|Specialist", candidate, re.I):
                return candidate

    stem = Path(filename).stem
    stem = re.sub(r"^\s*\d{4,}[_\-\s]*", "", stem)
    stem = re.sub(r"(?i)\bSOW\b|\bEPT\d+\b|\b(?:replacement)?JD\b", " ", stem)
    stem = re.sub(r"[_-]+", " ", stem)
    stem = re.sub(r"\s+", " ", stem).strip()
    stem = re.sub(r"(?i)EmbeddedDevelopers?", "Embedded Developer", stem)
    stem = re.sub(r"(?i)SoftwareDevelopers?", "Software Developer", stem)
    stem = re.sub(r"(?i)EmbeddedEngineers?", "Embedded Engineer", stem)
    stem = re.sub(r"(?i)SoftwareEngineers?", "Software Engineer", stem)
    candidate = valid(re.sub(r"\s+", " ", stem).strip(" _-"))
    return candidate[:120] if candidate else "Role title not identified"
"""

skill_sections = r"""
def _extract_skill_sections(text: str) -> tuple[list[str], list[str]]:
    lines = _lines(text)
    mandatory_headers = re.compile(
        r"^(?:expected\s+skill\s+set|mandatory\s+skills?|required\s+skills?|must\s+have\s+skills?)\s*:?\s*(.*)$", re.I)
    desirable_headers = re.compile(
        r"^(?:good\s+to\s+have(?:\s+skills?)?|desirable\s+skills?|preferred\s+skills?|nice\s+to\s+have)\s*:?\s*(.*)$", re.I)
    stop_headers = re.compile(
        r"^(?:experience\s*:|education\b|qualification\b|deliverables\b|tasks\s*/?\s*responsibilities\b|"
        r"responsibilities\b|scope\s+of\s+work\b|work\s+location\b|location\s*:|acceptance\s+criteria\b|"
        r"end\s+results\b|schedules?\b|additional\s+information\b|references?\b|requirements\b|"
        r"time\s*&\s*material\b|progress\s*/\s*compliance\b|transmission\s*/\s*delivery\b|third\s+party\b|"
        r"open\s+source\b|communication\b|general\s*$)", re.I)
    buckets = {"mandatory": [], "desirable": []}
    active = None
    for line in lines:
        value = line.strip(" \tÃ¢â‚¬Â¢-*")
        if not value:
            continue
        if re.match(r"^\d+(?:\.\d+)*\s+.+\s+\d+\s*$", value):
            active = None
            continue
        m = mandatory_headers.match(value)
        if m:
            active = "mandatory"
            if m.group(1).strip() and m.group(1).strip() != "*":
                buckets[active].append(m.group(1).strip())
            continue
        m = desirable_headers.match(value)
        if m:
            active = "desirable"
            if m.group(1).strip() and m.group(1).strip() != "*":
                buckets[active].append(m.group(1).strip())
            continue
        if stop_headers.match(value) or re.match(r"^\d+(?:\.\d+)*\s+", value):
            active = None
            continue
        if active:
            buckets[active].append(value)

    def clean(value):
        value = re.sub(r"\s+", " ", value).strip(" .:;")
        value = re.sub(r"^(?:must\s+have|need\s+to\s+have|needs?\s+to\s+have)\s+", "", value, flags=re.I)
        return re.sub(r"\s+(?:etc\.?|and so on)$", "", value, flags=re.I).strip(" .:;")

    def split_items(items):
        candidates = []
        for raw in items:
            raw = clean(raw)
            if not raw:
                continue
            if re.search(r"\blike\s+", raw, re.I):
                before, after = re.split(r"\blike\s+", raw, maxsplit=1, flags=re.I)
                if clean(before):
                    candidates.append(clean(before))
                candidates.extend(clean(x) for x in re.split(r"\s*[,;]\s*", after) if clean(x))
            elif re.search(r"\([^)]*,[^)]*\)", raw):
                before, rest = raw.split("(", 1)
                inside, after = rest.split(")", 1)
                if clean(before):
                    candidates.append(clean(before))
                candidates.extend(clean(x) for x in re.split(r"\s*[,;]\s*", inside) if clean(x))
                if clean(after):
                    candidates.append(clean(after))
            else:
                candidates.append(raw)
        result, seen = [], set()
        for item in candidates:
            item = clean(item)
            if not item or len(item) < 2 or len(item) > 180:
                continue
            key = re.sub(r"[^a-z0-9]+", "", item.casefold())
            if key and key not in seen:
                seen.add(key)
                result.append(item)
        return result
    return split_items(buckets["mandatory"]), split_items(buckets["desirable"])
"""

source = replace_function(source, "_filename_sow", filename_sow)
source = replace_function(source, "_role_title", role_title)
source = replace_function(source, "_extract_skill_sections", skill_sections)

old_desc = """        r"^\\s*2\\s+References", r"^\\s*3\\s+Requirements",
        r"^\\s*Project Activities", r"^\\s*Resource Plan",
        r"^\\s*Project Deliverables", r"^\\s*Key Performance Indicator",
        r"^\\s*Out of Scope",
    ], 5000)"""
new_desc = """        r"^\\s*2\\s+References", r"^\\s*3\\s+Requirements",
        r"^\\s*Tasks\\s*/?\\s*Responsibilities\\s*:?\\s*$",
        r"^\\s*Expected\\s+Skill\\s+Set\\s*:?\\s*$",
        r"^\\s*Good\\s+to\\s+Have\\s+Skills?\\s*:?\\s*$",
        r"^\\s*Experience\\s*:",
        r"^\\s*Project Activities", r"^\\s*Resource Plan",
        r"^\\s*Project Deliverables", r"^\\s*Key Performance Indicator",
        r"^\\s*Out of Scope",
    ], 5000)"""
if old_desc not in source:
    raise RuntimeError("Description boundary block not found; parser was not written.")
source = source.replace(old_desc, new_desc, 1)

old_resp = """        r"^\\s*Key Performance Indicator", r"^\\s*Out of Scope",
    ], 5000)"""
new_resp = """        r"^\\s*Key Performance Indicator", r"^\\s*Out of Scope",
        r"^\\s*Expected\\s+Skill\\s+Set\\s*:?\\s*$",
        r"^\\s*Good\\s+to\\s+Have\\s+Skills?\\s*:?\\s*$",
        r"^\\s*Experience\\s*:",
    ], 5000)"""
if old_resp not in source:
    raise RuntimeError("Responsibilities boundary block not found; parser was not written.")
source = source.replace(old_resp, new_resp, 1)

parser.write_text(source, encoding="utf-8")
py_compile.compile(str(parser), doraise=True)
print("Stage 1.4.5 source patch and Python compile: PASS")
'@

$TempPatcher = Join-Path $env:TEMP "talentflow_stage1_4_5_patch.py"
Set-Content -Path $TempPatcher -Value $Patcher -Encoding UTF8
try {
    & $Python $TempPatcher $Parser
    if ($LASTEXITCODE -ne 0) { throw "Patcher failed with exit code $LASTEXITCODE" }
    Write-Host "Stage 1.4.5 installed successfully." -ForegroundColor Green
    Write-Host "Backup: $BackupDir" -ForegroundColor Cyan
    Write-Host "Database was not accessed or modified." -ForegroundColor Green
}
catch {
    Copy-Item (Join-Path $BackupDir "sow_parser.py") $Parser -Force
    Write-Host "Patch failed. Original parser restored from backup." -ForegroundColor Red
    throw
}
finally {
    Remove-Item $TempPatcher -Force -ErrorAction SilentlyContinue
}
