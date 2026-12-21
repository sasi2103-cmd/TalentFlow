# TalentFlow Stage 1.4.6 installer
# Save in D:\TalentFlow\backend, then run .\Install-Stage1_4_6.ps1
$ErrorActionPreference = "Stop"
$Backend = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $Backend) { $Backend = (Get-Location).Path }
$Parser = Join-Path $Backend "app\sow_parser.py"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Parser)) { throw "Parser not found: $Parser" }
if (-not (Test-Path $Python)) { throw "Virtual environment Python not found: $Python" }

$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupDir = Join-Path "D:\TalentFlow_Backups" "Stage1_4_6_$Stamp"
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

role_title = r"""
def _role_title(text: str, filename: str) -> str:
    generic = {"skill set", "skills", "requirements", "description", "role",
               "position", "job description", "expected skill set"}

    def valid(value):
        value = _clean(value)
        if not value or len(value) > 150:
            return ""
        if value.casefold().strip(" :.-") in generic:
            return ""
        if re.match(r"^(?:location|business model|experience|good to have|expected skill set)\b", value, re.I):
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

    # Filename fallback: remove concatenated SOW and JD suffixes.
    stem = Path(filename).stem
    stem = re.sub(r"^\s*\d{4,}[_\-\s]*", "", stem)
    stem = re.sub(r"(?i)SOW", " ", stem)
    stem = re.sub(r"(?i)EPT\d+", " ", stem)
    stem = re.sub(r"(?i)Replacement\s*JD$", " ", stem)
    stem = re.sub(r"(?i)ReplacementJD$", " ", stem)
    stem = re.sub(r"(?i)JD$", " ", stem)
    stem = re.sub(r"[_-]+", " ", stem)
    stem = re.sub(r"(?i)EmbeddedDevelopers?", "Embedded Developer", stem)
    stem = re.sub(r"(?i)SoftwareDevelopers?", "Software Developer", stem)
    stem = re.sub(r"(?i)EmbeddedEngineers?", "Embedded Engineer", stem)
    stem = re.sub(r"(?i)SoftwareEngineers?", "Software Engineer", stem)
    stem = re.sub(r"\s+", " ", stem).strip(" _-")
    candidate = valid(stem)
    return candidate[:120] if candidate else "Role title not identified"
"""

source = replace_function(source, "_role_title", role_title)

old_desc = """        r"^\\s*Tasks\\s*/?\\s*Responsibilities\\s*:?\\s*$",
        r"^\\s*Expected\\s+Skill\\s+Set\\s*:?\\s*$","""
new_desc = """        r"^\\s*Skill\\s+set\\s*$",
        r"^\\s*Tasks\\s*/?\\s*Responsibilities\\s*:?\\s*$",
        r"^\\s*Expected\\s+Skill\\s+Set\\s*:?\\s*$","""
if old_desc not in source:
    raise RuntimeError("Description stop-pattern anchor not found; parser was not written.")
source = source.replace(old_desc, new_desc, 1)

anchor = "    # Include explicit role description / purpose paragraph if Scope section is mostly a table."
if anchor not in source:
    raise RuntimeError("Responsibilities cleanup insertion point not found; parser was not written.")
cleanup = """    responsibilities = re.sub(
        r"^\\s*Tasks\\s*/?\\s*Responsibilities\\s*:\\s*\\*?\\s*",
        "", responsibilities, count=1, flags=re.I
    )
"""
source = source.replace(anchor, cleanup + anchor, 1)

parser.write_text(source, encoding="utf-8")
py_compile.compile(str(parser), doraise=True)
print("Stage 1.4.6 source patch and Python compile: PASS")
print("Updated title fallback, description boundary and responsibility label cleanup.")
'@

$TempPatcher = Join-Path $env:TEMP "talentflow_stage1_4_6_patch.py"
Set-Content -Path $TempPatcher -Value $Patcher -Encoding UTF8
try {
    & $Python $TempPatcher $Parser
    if ($LASTEXITCODE -ne 0) { throw "Patcher failed with exit code $LASTEXITCODE" }
    Write-Host "Stage 1.4.6 installed successfully." -ForegroundColor Green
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
