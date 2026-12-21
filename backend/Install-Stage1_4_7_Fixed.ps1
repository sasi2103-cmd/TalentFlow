# TalentFlow Stage 1.4.7 installer (corrected)
$ErrorActionPreference = "Stop"

$backend = Split-Path -Parent $MyInvocation.MyCommand.Path
$parser = Join-Path $backend "app\sow_parser.py"
if (-not (Test-Path $parser)) { throw "Parser not found: $parser" }

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backupDir = "D:\TalentFlow_Backups\Stage1_4_7_Fixed_$stamp"
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
$backupFile = Join-Path $backupDir "sow_parser.py"
Copy-Item $parser $backupFile -Force
Write-Host "Parser backup created: $backupFile"

$source = [System.IO.File]::ReadAllText($parser, [System.Text.Encoding]::UTF8)

# Patch the description stop list using a newline-independent exact token.
$skillStopToken = 'r"^\s*Skill\s+set\s*$",'
$count = ([regex]::Matches($source, [regex]::Escape($skillStopToken))).Count
if ($count -ne 1) {
    throw "Expected exactly one description Skill set stop token; found $count. No parser changes were applied."
}
$replacement = @'
r"^\s*Sl\.?\s*No\.?\s*$",
        r"^\s*Requirements\s*$",
        r"^\s*Description\s*$",
        r"^\s*Skill\s+set\s*$",
'@
$source = $source.Replace($skillStopToken, $replacement.TrimEnd("`r", "`n"))

# Replace split_items() so each original source statement stays grouped.
$startMarker = '    def split_items(items):'
$endMarker = '    return split_items(buckets["mandatory"]), split_items(buckets["desirable"])'
$start = $source.IndexOf($startMarker, [System.StringComparison]::Ordinal)
$end = $source.IndexOf($endMarker, $start, [System.StringComparison]::Ordinal)
if ($start -lt 0 -or $end -lt 0) {
    throw "Could not locate skill split_items() block. Original parser remains unchanged."
}
$end += $endMarker.Length

$newSkillBlock = @'
    def split_items(items):
        # Keep each source statement intact. Comma-separated examples and
        # parenthetical lists remain attached to their original skill context.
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

$updated = $source.Substring(0, $start) + $newSkillBlock + $source.Substring($end)

$python = Join-Path $backend ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Python virtual environment not found: $python" }
$tempParser = Join-Path $backupDir "sow_parser_stage1_4_7_test.py"
[System.IO.File]::WriteAllText($tempParser, $updated, (New-Object System.Text.UTF8Encoding($false)))
& $python -m py_compile $tempParser
if ($LASTEXITCODE -ne 0) {
    Remove-Item $tempParser -Force -ErrorAction SilentlyContinue
    throw "Python compile failed. Active parser was not changed."
}

Copy-Item $tempParser $parser -Force
Remove-Item $tempParser -Force
Write-Host "Stage 1.4.7 source patch and Python compile: PASS" -ForegroundColor Green
Write-Host "Updated description boundary and grouped skill extraction."
Write-Host "Stage 1.4.7 installed successfully." -ForegroundColor Green
Write-Host "Backup: $backupDir"
Write-Host "Database was not accessed or modified."
