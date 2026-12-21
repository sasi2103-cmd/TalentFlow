
# ============================================================
# TalentFlow - Consolidated Code and Data Review Package
# Source: D:\TalentFlow
# Output: D:\TalentFlow_Review
#
# Excludes:
# - .env files and secrets
# - Python virtual environments and caches
# - node_modules and build output
# - Uploaded resumes and documents
# - Git history and previous backup folders
#
# Full database inclusion requires explicit confirmation.
# ============================================================

$ErrorActionPreference = "Stop"

$ProjectRoot = "D:\TalentFlow"
$OutputRoot  = "D:\TalentFlow_Review"
$Stamp       = Get-Date -Format "yyyyMMdd_HHmmss"
$PackageName = "TalentFlow_Review_$Stamp"
$Stage       = Join-Path $OutputRoot $PackageName
$ZipFile     = Join-Path $OutputRoot "$PackageName.zip"

if (-not (Test-Path $ProjectRoot)) {
    throw "Project folder not found: $ProjectRoot"
}

New-Item -ItemType Directory -Path $OutputRoot -Force | Out-Null
New-Item -ItemType Directory -Path $Stage -Force | Out-Null

Write-Host "`n===== TALENTFLOW PACKAGE CREATION =====" -ForegroundColor Cyan
Write-Host "Project: $ProjectRoot"
Write-Host "Staging: $Stage"

# Directories excluded anywhere in the project.
$ExcludedDirectories = @(
    ".git", ".venv", "venv", "env",
    "node_modules", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".angular", "dist", "build",
    "coverage", "uploads", "resumes", "documents",
    "logs", "backups", "archive", ".idea", ".vscode"
)

# Files excluded for security or size.
$ExcludedFilePatterns = @(
    ".env",
    ".env.*",
    "*.db",
    "*.sqlite",
    "*.sqlite3",
    "*.db-wal",
    "*.db-shm",
    "*.log",
    "*.pyc",
    "*.pyo",
    "*.pem",
    "*.key",
    "*.pfx",
    "*.p12",
    "id_rsa",
    "id_ed25519",
    "secrets.*",
    "*credentials*",
    "*password*"
)

$CopiedCount = 0
$SkippedCount = 0

$Files = Get-ChildItem $ProjectRoot -File -Recurse -Force

foreach ($File in $Files) {

    $Relative = $File.FullName.Substring($ProjectRoot.Length).TrimStart("\")
    $Parts = $Relative -split "[\\/]"

    # Skip excluded directories.
    $SkipDirectory = $false
    foreach ($Part in $Parts) {
        if ($ExcludedDirectories -contains $Part) {
            $SkipDirectory = $true
            break
        }
    }

    if ($SkipDirectory) {
        $SkippedCount++
        continue
    }

    # Skip sensitive file patterns.
    $SkipFile = $false
    foreach ($Pattern in $ExcludedFilePatterns) {
        if ($File.Name -like $Pattern) {
            $SkipFile = $true
            break
        }
    }

    if ($SkipFile) {
        $SkippedCount++
        continue
    }

    # Avoid unexpectedly large files.
    if ($File.Length -gt 50MB) {
        Write-Host "Skipped large file: $Relative" -ForegroundColor Yellow
        $SkippedCount++
        continue
    }

    $Destination = Join-Path $Stage $Relative
    $DestinationDirectory = Split-Path $Destination -Parent

    New-Item -ItemType Directory -Path $DestinationDirectory -Force |
        Out-Null

    Copy-Item $File.FullName $Destination -Force
    $CopiedCount++
}

Write-Host "`nSource files copied: $CopiedCount"
Write-Host "Files excluded: $SkippedCount"

# ------------------------------------------------------------
# Include full SQLite database only after explicit confirmation.
# This database may contain candidate and resume information.
# ------------------------------------------------------------

$DatabasePath = Join-Path $ProjectRoot "backend\talentflow.db"

if (Test-Path $DatabasePath) {

    Write-Host "`nWARNING: The TalentFlow database may contain:" -ForegroundColor Yellow
    Write-Host "- Candidate names and contact information"
    Write-Host "- Resume text and recruitment records"
    Write-Host "- Customer and requirement information"
    Write-Host ""
    Write-Host "The database will be included in the ZIP only if you type YES."

    $IncludeDatabase = Read-Host "Include full database in review package? (YES/NO)"

    if ($IncludeDatabase -ceq "YES") {

        $Python = Join-Path $ProjectRoot "backend\.venv\Scripts\python.exe"

        if (-not (Test-Path $Python)) {
            throw "Backend Python not found: $Python"
        }

        $DestinationDb = Join-Path $Stage "review_data\talentflow.db"
        New-Item -ItemType Directory `
            -Path (Split-Path $DestinationDb -Parent) -Force |
            Out-Null

        $env:TF_SOURCE_DB = $DatabasePath
        $env:TF_DESTINATION_DB = $DestinationDb

        @'
import os
import sqlite3

source = os.environ["TF_SOURCE_DB"]
destination = os.environ["TF_DESTINATION_DB"]

src = sqlite3.connect(source)
dst = sqlite3.connect(destination)

try:
    src.backup(dst)
    result = dst.execute("PRAGMA integrity_check").fetchone()[0]
    print("Database backup integrity:", result)

    if result != "ok":
        raise RuntimeError("Database integrity check failed")

    tables = dst.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table' AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """).fetchall()

    print("\nDatabase tables and record counts:")
    for (table,) in tables:
        safe_table = table.replace('"', '""')
        count = dst.execute(
            f'SELECT COUNT(*) FROM "{safe_table}"'
        ).fetchone()[0]
        print(f"{table}: {count}")

finally:
    dst.close()
    src.close()
'@ | Set-Content (Join-Path $Stage "database_backup_check.py") -Encoding UTF8

        & $Python (Join-Path $Stage "database_backup_check.py")

        if ($LASTEXITCODE -ne 0) {
            throw "Database backup verification failed."
        }

        Write-Host "Full database included." -ForegroundColor Green
    }
    else {
        Write-Host "Full database excluded." -ForegroundColor Yellow
    }
}
else {
    Write-Host "Database not found: $DatabasePath" -ForegroundColor Yellow
}

# ------------------------------------------------------------
# Create package manifest.
# ------------------------------------------------------------

$Manifest = @()
$Manifest += "TalentFlow consolidated review package"
$Manifest += "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
$Manifest += "Project root: $ProjectRoot"
$Manifest += "Source files copied: $CopiedCount"
$Manifest += "Files excluded: $SkippedCount"
$Manifest += ""
$Manifest += "File inventory:"

Get-ChildItem $Stage -File -Recurse |
    ForEach-Object {
        $Relative = $_.FullName.Substring($Stage.Length).TrimStart("\")
        $Manifest += "$Relative | $($_.Length) bytes"
    }

$Manifest | Set-Content (Join-Path $Stage "PACKAGE_MANIFEST.txt") -Encoding UTF8

# ------------------------------------------------------------
# Create ZIP.
# ------------------------------------------------------------

if (Test-Path $ZipFile) {
    Remove-Item $ZipFile -Force
}

Compress-Archive -Path (Join-Path $Stage "*") `
    -DestinationPath $ZipFile -CompressionLevel Optimal

if (-not (Test-Path $ZipFile)) {
    throw "ZIP package creation failed."
}

$ZipInfo = Get-Item $ZipFile

Write-Host "`n===== PACKAGE COMPLETED =====" -ForegroundColor Green
Write-Host "ZIP file: $ZipFile"
Write-Host "ZIP size: $([Math]::Round($ZipInfo.Length / 1MB, 2)) MB"
Write-Host "Staging folder: $Stage"

Write-Host "`nReview the package contents before uploading."
Write-Host "Do not share the package if it contains data you are not authorized to disclose."
