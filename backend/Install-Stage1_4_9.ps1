# TalentFlow Stage 1.4.9 installer
# Accuracy hardening: reject generic titles and non-skill SOW prose;
# handle single/missing experience values consistently.
# Annexure 1 is intentionally ignored. Database is not accessed.
$ErrorActionPreference = "Stop"

$backend = Split-Path -Parent $MyInvocation.MyCommand.Path
$parser = Join-Path $backend "app\sow_parser.py"
$python = Join-Path $backend ".venv\Scripts\python.exe"

if (-not (Test-Path $parser)) { throw "Parser not found: $parser" }
if (-not (Test-Path $python)) { throw "Python virtual environment not found: $python" }

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backupDir = "D:\TalentFlow_Backups\Stage1_4_9_$stamp"
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
$backupFile = Join-Path $backupDir "sow_parser.py"
Copy-Item $parser $backupFile -Force
Write-Host "Parser backup created: $backupFile"

$source = [System.IO.File]::ReadAllText($parser, [System.Text.Encoding]::UTF8)

function Replace-PythonBlock([string]$Text, [string]$StartMarker, [string]$EndMarker, [string]$Replacement, [string]$Label) {
    $start = $Text.IndexOf($StartMarker, [System.StringComparison]::Ordinal)
    if ($start -lt 0) { throw "Could not locate $Label start marker. Active parser was not changed." }
    $end = $Text.IndexOf($EndMarker, $start, [System.StringComparison]::Ordinal)
    if ($end -lt 0) { throw "Could not locate $Label end marker. Active parser was not changed." }
    return $Text.Substring(0, $start) + $Replacement + $Text.Substring($end)
}

$newRoleTitle = @'
def _role_title(text: str, filename: str) -> str:
    generic = {
        "skill", "skills", "skill set", "technical skills", "mandatory",
        "mandatory skills", "requirements", "description", "including",
        "role", "position", "job description", "expected skill set",
        "good to have", "preferred skills", "responsibilities",
    }

    def valid(value):
        value = _clean(value).strip(" :.-_")
        if not value or len(value) > 120:
            return ""
        folded = value.casefold()
        if folded in generic:
            return ""
        if re.match(
            r"^(?:skill|skills|including|description|requirements|location|"
            r"business model|experience|good to have|mandatory|preferred)\b",
            value, re.I
        ):
            return ""
        if re.search(r"\b(?:refer below|annexure|bgsw shall|service provider|"
                     r"vendor shall|scope of work|not in scope)\b", value, re.I):
            return ""
        return value

    lines = _lines(text)

    # Explicit role/title labels have the highest priority.
    for i, line in enumerate(lines):
        m = re.match(r"^(?:Job\s+Title|Position\s+Title|Position|Role\s+Title|Role)\s*:\s*(.+)$", line, re.I)
        if m:
            candidate = valid(m.group(1))
            if candidate:
                return candidate
        if re.match(r"^(?:Job\s+Title|Position\s+Title|Position|Role\s+Title|Role)\s*:\s*$", line, re.I):
            if i + 1 < len(lines):
                candidate = valid(lines[i + 1])
                if candidate and re.search(
                    r"\b(?:Engineer|Developer|Architect|Manager|Analyst|Technician|Specialist|Consultant)\b",
                    candidate, re.I
                ):
                    return candidate

    # Structured metadata fallback is accepted only when it resembles a role,
    # never for generic values such as "Skill" or "including".
    for line in lines:
        m = re.match(r"^Description\s+(.+?)\s*$", line, re.I)
        if not m:
            continue
        metadata_title = re.sub(r"[_-]+", " ", m.group(1)).strip()
        candidate = valid(metadata_title)
        if candidate and re.search(
            r"\b(?:Engineer|Developer|Architect|Manager|Analyst|Technician|Specialist|Consultant)\b",
            candidate, re.I
        ):
            return candidate[:120]

    # Filename fallback, with common concatenated role tokens normalised.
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


'@
$source = Replace-PythonBlock $source "def _role_title(text: str, filename: str) -> str:" "def _extract_acceptance(text: str) -> str:" $newRoleTitle "role title function"

$newExperience = @'
def _experience(text: str):
    """Return an explicit experience range; otherwise apply approved defaults."""
    # Prefer a clearly labelled experience section to avoid unrelated numbers.
    labelled = re.search(
        r"(?:experience|work\s+experience|relevant\s+experience)\s*"
        r"(?:required|range)?\s*[:\-]?\s*"
        r"(\d{1,2})\s*(?:-|\u2013|\u2014|to)\s*(\d{1,2})\s*(?:years?|yrs?)\b",
        text, re.I
    )
    if labelled:
        low, high = int(labelled.group(1)), int(labelled.group(2))
        return (low, high, _clean(labelled.group(0))) if high >= low else (2, 5, "")

    m = re.search(
        r"(?<!\d)(\d{1,2})\s*(?:-|\u2013|\u2014|to)\s*(\d{1,2})\s*(?:years?|yrs?)\b",
        text, re.I
    )
    if m:
        low, high = int(m.group(1)), int(m.group(2))
        if high >= low:
            return low, high, _clean(m.group(0))

    m = re.search(
        r"(\d{1,2})\s*\+\s*(?:years?|yrs?)\s+(?:of\s+)?experience",
        text, re.I
    )
    if m:
        years = int(m.group(1))
        return years, years, _clean(m.group(0))

    m = re.search(
        r"(\d{1,2})\s*(?:years?|yrs?)\s+(?:of\s+)?(?:relevant\s+)?experience",
        text, re.I
    )
    if m:
        years = int(m.group(1))
        return years, years, _clean(m.group(0))

    # Approved TalentFlow defaults when the document contains no usable value.
    return 2, 5, ""


'@
$source = Replace-PythonBlock $source "def _experience(text: str):" "def _role_title(text: str, filename: str) -> str:" $newExperience "experience function"

# Add a conservative quality gate to the existing skill collector.
$oldAdd = @'
    def add(bucket, value):
        value = re.sub(r"\s+", " ", value or "").strip(" \t-*â€¢.:;")
        if not value:
            return
        if re.match(r"^(?:refer\s+annexure|see\s+annexure|annexure\s*[-:]?)\b", value, re.I):
            return
        buckets[bucket].append(value)
'@
if (-not $source.Contains($oldAdd)) {
    # UTF-8 bullet rendering differs across PowerShell hosts; use function boundaries.
    $addStart = $source.IndexOf("    def add(bucket, value):", [System.StringComparison]::Ordinal)
    $addEndMarker = "    for raw_line in lines:"
    $addEnd = $source.IndexOf($addEndMarker, $addStart, [System.StringComparison]::Ordinal)
    if ($addStart -lt 0 -or $addEnd -lt 0) {
        throw "Could not locate skill collector quality gate. Active parser was not changed."
    }
} else {
    $addStart = $source.IndexOf("    def add(bucket, value):", [System.StringComparison]::Ordinal)
    $addEnd = $source.IndexOf("    for raw_line in lines:", $addStart, [System.StringComparison]::Ordinal)
}

$newAdd = @'
    def add(bucket, value):
        value = re.sub(r"\s+", " ", value or "").strip(" \t-*•.:;")
        if not value:
            return
        # Annexure references are intentionally ignored.
        if re.match(r"^(?:refer\s+annexure|see\s+annexure|annexure\s*[-:]?)\b", value, re.I):
            return
        # Reject generic SOW/vendor-management prose that is not a skill.
        if re.match(
            r"^(?:refer\s+below|bgsw\s+shall|the\s+service\s+provider|"
            r"service\s+provider\s+shall|vendor\s+shall|supplier\s+shall|"
            r"the\s+vendor\s+shall|not\s+in\s+scope|scope\s+of\s+work|"
            r"the\s+following\s+activities|activities\s+in\s+a\s+month|"
            r"resource\s+replacement|replacement\s+of\s+resources|"
            r"communication\s+model|service\s+hours|purchase\s+order)\b",
            value, re.I
        ):
            return
        if len(value) > 260:
            return
        buckets[bucket].append(value)

'@
$source = $source.Substring(0, $addStart) + $newAdd + $source.Substring($addEnd)

$tempParser = Join-Path $backupDir "sow_parser_stage1_4_9_test.py"
[System.IO.File]::WriteAllText($tempParser, $source, (New-Object System.Text.UTF8Encoding($false)))
& $python -m py_compile $tempParser
if ($LASTEXITCODE -ne 0) {
    Remove-Item $tempParser -Force -ErrorAction SilentlyContinue
    throw "Python compile failed. Active parser was not changed."
}

Copy-Item $tempParser $parser -Force
Remove-Item $tempParser -Force

Write-Host "Stage 1.4.9 source patch and Python compile: PASS" -ForegroundColor Green
Write-Host "Improved generic-title rejection and role metadata validation."
Write-Host "Filtered generic SOW/vendor prose from skill extraction."
Write-Host "Experience defaults: minimum 2 years, maximum 5 years when missing."
Write-Host "Annexure 1 remains ignored."
Write-Host "Stage 1.4.9 installed successfully." -ForegroundColor Green
Write-Host "Backup: $backupDir"
Write-Host "Database was not accessed or modified."
