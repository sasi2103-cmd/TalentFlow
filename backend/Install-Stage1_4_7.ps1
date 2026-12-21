# TalentFlow Stage 1.4.7 installer
# Updates description boundaries and preserves complete skill statements.
$ErrorActionPreference = "Stop"

$backend = Split-Path -Parent $MyInvocation.MyCommand.Path
$parser = Join-Path $backend "app\sow_parser.py"
if (-not (Test-Path $parser)) {
    throw "Parser not found: $parser"
}

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backupDir = "D:\TalentFlow_Backups\Stage1_4_7_$stamp"
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
$backupFile = Join-Path $backupDir "sow_parser.py"
Copy-Item $parser $backupFile -Force
Write-Host "Parser backup created: $backupFile"

$source = Get-Content $parser -Raw -Encoding UTF8

# 1) Stop the Scope of Work description before table column headings.
$oldDescriptionStops = @'
        r"^\s*2\s+References", r"^\s*3\s+Requirements",
        r"^\s*Skill\s+set\s*$",
'@
$newDescriptionStops = @'
        r"^\s*2\s+References", r"^\s*3\s+Requirements",
        r"^\s*Sl\.?\s*No\.?\s*$",
        r"^\s*Requirements\s*$",
        r"^\s*Description\s*$",
        r"^\s*Skill\s+set\s*$",
'@
if (-not $source.Contains($oldDescriptionStops)) {
    throw "Could not locate the Stage 1.4.6 description stop-pattern block. No parser changes were applied."
}
$source = $source.Replace($oldDescriptionStops, $newDescriptionStops)

# 2) Preserve each source skill statement as a meaningful group.
#    Do not split examples in parentheses or after words such as 'like'.
$startMarker = "    def split_items(items):"
$endMarker = "    return split_items(buckets[`"mandatory`"]), split_items(buckets[`"desirable`"])"
$start = $source.IndexOf($startMarker)
$end = $source.IndexOf($endMarker, $start)
if ($start -lt 0 -or $end -lt 0) {
    throw "Could not locate skill split_items() block. No parser changes were applied."
}
$end = $end + $endMarker.Length

$newSkillBlock = @'
    def split_items(items):
        # Preserve source statements as grouped skills. Splitting commas or
        # parenthetical examples can destroy relationships (e.g. SPI/I2C/DMA
        # are examples of embedded hardware interfaces).
        result, seen = [], set()
        for raw in items:
            item = clean(raw)
            if not item or len(item) < 2 or len(item) > 500:
                continue
            key = re.sub(r"[^a-z0-9]+", "", item.casefold())
            if key and key not in seen:
                seen.add(key)
                result.append(item)
        return result
    return split_items(buckets["mandatory"]), split_items(buckets["desirable"])
'@
$source = $source.Substring(0, $start) + $newSkillBlock + $source.Substring($end)

# 3) Validate source compiles before replacing the active parser.
$tempParser = Join-Path $backupDir "sow_parser_stage1_4_7_test.py"
Set-Content -Path $tempParser -Value $source -Encoding UTF8
$python = Join-Path $backend ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Python virtual environment not found: $python"
}
& $python -m py_compile $tempParser
if ($LASTEXITCODE -ne 0) {
    throw "Python compile failed. Original parser remains unchanged."
}

Copy-Item $tempParser $parser -Force
Remove-Item $tempParser -Force
Write-Host "Stage 1.4.7 source patch and Python compile: PASS" -ForegroundColor Green
Write-Host "Updated description boundary and grouped skill extraction."
Write-Host "Stage 1.4.7 installed successfully." -ForegroundColor Green
Write-Host "Backup: $backupDir"
Write-Host "Database was not accessed or modified."
