# TalentFlow Stage 1.4.8 installer
# Scope: broader skill-heading/table extraction and metadata-based title fallback.
# Annexure 1 is intentionally ignored. No database changes.
$ErrorActionPreference = "Stop"

$backend = Split-Path -Parent $MyInvocation.MyCommand.Path
$parser = Join-Path $backend "app\sow_parser.py"
$python = Join-Path $backend ".venv\Scripts\python.exe"

if (-not (Test-Path $parser)) { throw "Parser not found: $parser" }
if (-not (Test-Path $python)) { throw "Python virtual environment not found: $python" }

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backupDir = "D:\TalentFlow_Backups\Stage1_4_8_$stamp"
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
$backupFile = Join-Path $backupDir "sow_parser.py"
Copy-Item $parser $backupFile -Force
Write-Host "Parser backup created: $backupFile"

$source = [System.IO.File]::ReadAllText($parser, [System.Text.Encoding]::UTF8)

$startMarker = "def _extract_skill_sections(text: str) -> tuple[list[str], list[str]]:"
$endMarker = "def _extract_skills(text: str) -> str:"
$start = $source.IndexOf($startMarker, [System.StringComparison]::Ordinal)
$end = $source.IndexOf($endMarker, $start, [System.StringComparison]::Ordinal)
if ($start -lt 0 -or $end -lt 0) {
    throw "Could not locate skill extraction function boundaries. Active parser was not changed."
}

$newFunction = @'
def _extract_skill_sections(text: str) -> tuple[list[str], list[str]]:
    """Extract mandatory/desirable skills from headings, bullets and skill tables.

    Source statements are retained as evidence. Annexure references are not
    followed or interpreted; only content present in this document is used.
    """
    lines = _lines(text)
    mandatory_headers = re.compile(
        r"^(?:expected\s+skill\s+set|mandatory(?:\s+skills?)?|required\s+skills?|"
        r"must\s+have(?:\s+skills?)?|technical\s+skills|skill\s+set)\s*:?\s*(.*)$",
        re.I,
    )
    desirable_headers = re.compile(
        r"^(?:good\s+to\s+have(?:\s+skills?)?|desirable\s+skills?|"
        r"preferred\s+skills?|nice\s+to\s+have)\s*:?\s*(.*)$",
        re.I,
    )
    table_header = re.compile(r"^mandatory\s*/\s*preferred\s+skills?\s*:?\s*$", re.I)
    table_column = re.compile(r"^(?:technical\s+skills|mandatory\s+or\s+preferred\??|"
                              r"min\.?\s*yrs?.*|s\.?\s*no\.?)$", re.I)
    stop_headers = re.compile(
        r"^(?:experience\s*(?:range)?\s*:|education\b|qualification\b|deliverables\b|"
        r"tasks\s*/?\s*responsibilities\b|responsibilities\b|scope\s+of\s+work\b|"
        r"work\s+location\b|location\s*:|acceptance\s+criteria\b|end\s+results\b|"
        r"schedules?\b|additional\s+information\b|references?\b|requirements\b|"
        r"time\s*&\s*material\b|progress\s*/\s*compliance\b|transmission\s*/\s*delivery\b|"
        r"third\s+party\b|open\s+source\b|communication\b|general\s*$|"
        r"project\s+activities\b|resource\s+plan\b|project\s+deliverables\b|"
        r"key\s+performance\s+indicator\b|out\s+of\s+scope\b|the\s+job\s+is\s+for\b|"
        r"purchase\s+order\s+info\b|project\s+overview\b|softskills\b)",
        re.I,
    )

    buckets = {"mandatory": [], "desirable": []}
    active = None
    in_skill_table = False
    waiting_for_skill = False
    pending_skill = None

    def add(bucket, value):
        value = re.sub(r"\s+", " ", value or "").strip(" \t-*•.:;")
        if not value:
            return
        if re.match(r"^(?:refer\s+annexure|see\s+annexure|annexure\s*[-:]?)\b", value, re.I):
            return
        buckets[bucket].append(value)

    for raw_line in lines:
        value = raw_line.strip(" \t-*•")
        if not value:
            continue

        if table_header.match(value):
            in_skill_table = True
            active = None
            waiting_for_skill = False
            pending_skill = None
            continue

        if in_skill_table:
            if table_column.match(value):
                continue
            if re.fullmatch(r"\d{1,3}", value):
                waiting_for_skill = True
                pending_skill = None
                continue
            if re.fullmatch(r"\d{1,2}\s*(?:-|–|to)\s*\d{1,2}\s*(?:years?|yrs?).*", value, re.I):
                continue
            if value.casefold() in {"mandatory", "must have"}:
                if pending_skill:
                    add("mandatory", pending_skill)
                pending_skill = None
                waiting_for_skill = False
                continue
            if value.casefold() in {"preferred", "desirable", "good to have"}:
                if pending_skill:
                    add("desirable", pending_skill)
                pending_skill = None
                waiting_for_skill = False
                continue
            if waiting_for_skill and pending_skill is None:
                pending_skill = value
                waiting_for_skill = False
                continue
            # Some Word/PDF table extractions merge a skill with its evidence
            # or wrap a long skill over multiple lines. Preserve the text.
            if pending_skill:
                pending_skill = pending_skill + " " + value
                continue
            if stop_headers.match(value):
                in_skill_table = False
                pending_skill = None
                active = None
            continue

        if re.match(r"^\d+(?:\.\d+)*\s+.+\s+\d+\s*$", value):
            active = None
            continue

        m = mandatory_headers.match(value)
        if m:
            active = "mandatory"
            tail = m.group(1).strip()
            if tail and tail != "*":
                add(active, tail)
            continue

        m = desirable_headers.match(value)
        if m:
            active = "desirable"
            tail = m.group(1).strip()
            if tail and tail != "*":
                add(active, tail)
            continue

        if stop_headers.match(value) or re.match(r"^\d+(?:\.\d+)*\s+", value):
            active = None
            continue

        if active:
            add(active, value)

    def deduplicate(items):
        result, seen = [], set()
        for item in items:
            item = re.sub(r"\s+", " ", item).strip(" .:;")
            if not item or len(item) < 2 or len(item) > 500:
                continue
            key = re.sub(r"[^a-z0-9]+", "", item.casefold())
            if key and key not in seen:
                seen.add(key)
                result.append(item)
        return result

    return deduplicate(buckets["mandatory"]), deduplicate(buckets["desirable"])


'@

$updated = $source.Substring(0, $start) + $newFunction + $source.Substring($end)

# Add a metadata title fallback for structured SOW/JD PDFs where the role is
# present in a "Description <role>" metadata field but not in the filename.
$needle = '    # Filename fallback: remove concatenated SOW and JD suffixes.'
$metadataBlock = @'
    # Structured SOW/JD metadata fallback (e.g. "Description Embedded_C_Linux_ECT2").
    metadata = re.search(r"\bDescription\s+([A-Za-z][A-Za-z0-9_-]{2,})", text, re.I)
    if metadata:
        metadata_title = re.sub(r"[_-]+", " ", metadata.group(1)).strip()
        metadata_title = re.sub(r"\s+", " ", metadata_title)
        candidate = valid(metadata_title)
        if candidate and re.search(r"[A-Za-z]", candidate):
            return candidate[:120]

'@
if (-not $updated.Contains($needle)) {
    throw "Could not locate role-title filename fallback insertion point. Active parser was not changed."
}
$updated = $updated.Replace($needle, $metadataBlock + $needle)

$tempParser = Join-Path $backupDir "sow_parser_stage1_4_8_test.py"
[System.IO.File]::WriteAllText($tempParser, $updated, (New-Object System.Text.UTF8Encoding($false)))
& $python -m py_compile $tempParser
if ($LASTEXITCODE -ne 0) {
    Remove-Item $tempParser -Force -ErrorAction SilentlyContinue
    throw "Python compile failed. Active parser was not changed."
}

Copy-Item $tempParser $parser -Force
Remove-Item $tempParser -Force

Write-Host "Stage 1.4.8 source patch and Python compile: PASS" -ForegroundColor Green
Write-Host "Enabled additional skill headings and Mandatory/Preferred table extraction."
Write-Host "Added structured SOW metadata title fallback."
Write-Host "Annexure 1 is intentionally ignored; no annexure lookup was added."
Write-Host "Stage 1.4.8 installed successfully." -ForegroundColor Green
Write-Host "Backup: $backupDir"
Write-Host "Database was not accessed or modified."
