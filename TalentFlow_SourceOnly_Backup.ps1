# TalentFlow - SOURCE CODE ONLY backup
# Copies source code, configuration, documentation and support assets.
# Excludes databases, uploaded/runtime data, dependency folders and caches.

$ErrorActionPreference = "Stop"

$ProjectPath = "D:\TalentFlow"
$BackupRoot  = "D:\TalentFlow_Backups"
$Timestamp   = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupName  = "TalentFlow_Source_Backup_$Timestamp"
$BackupFolder = Join-Path $BackupRoot $BackupName
$ZipFile = "$BackupFolder.zip"

Write-Host "`n=== TalentFlow Source-Only Backup ===" -ForegroundColor Cyan

if (-not (Test-Path $ProjectPath)) {
    Write-Host "Project folder not found: $ProjectPath" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
New-Item -ItemType Directory -Path $BackupFolder -Force | Out-Null

# Common generated, dependency, uploaded and runtime-data directories.
$ExcludeDirs = @(
    "node_modules", ".angular", ".venv", "venv", "env",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".git", ".idea", ".vscode-server",
    "uploads", "upload", "resumes", "resume_files", "candidate_resumes",
    "documents", "jd_uploads", "attachments", "media",
    "instance", "runtime", "logs", "log", "tmp", "temp",
    "backups", "backup", "dist", "build", "coverage"
)

# Database files, logs, archives and generated binary artifacts.
$ExcludeFiles = @(
    "*.pyc", "*.pyo", "*.log",
    "*.db", "*.sqlite", "*.sqlite3", "*.dump", "*.bak",
    "*.zip", "*.7z", "*.rar",
    "*.wal", "*.shm"
)

Write-Host "Copying source code and support files..."
Write-Host "Project: $ProjectPath"
Write-Host "Destination: $BackupFolder"

robocopy $ProjectPath $BackupFolder /E /COPY:DAT /DCOPY:DAT /R:2 /W:2 `
    /XD $ExcludeDirs `
    /XF $ExcludeFiles

$CopyExitCode = $LASTEXITCODE

if ($CopyExitCode -ge 8) {
    Write-Host "Copy failed. Robocopy exit code: $CopyExitCode" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host "`nCreating ZIP archive..."
Compress-Archive -Path (Join-Path $BackupFolder '*') -DestinationPath $ZipFile -CompressionLevel Optimal

if (-not (Test-Path $ZipFile)) {
    throw "ZIP archive was not created."
}

$ZipInfo = Get-Item $ZipFile
$SizeMB = [math]::Round($ZipInfo.Length / 1MB, 2)

Write-Host "`n=== SOURCE BACKUP COMPLETED ===" -ForegroundColor Green
Write-Host "ZIP file: $ZipFile"
Write-Host "ZIP size: $SizeMB MB"
Write-Host "`nExcluded: databases, uploaded/runtime documents, dependencies, caches, logs and existing backups." -ForegroundColor Yellow
Write-Host "Review the backup contents before deleting or moving the original project data."
Read-Host "`nPress Enter to close"
