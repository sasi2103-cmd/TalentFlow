# TalentFlow Next - One-click backup
# Run this file from PowerShell. It backs up the project and optionally PostgreSQL.

$ErrorActionPreference = "Stop"

$ProjectPath = "D:\TalentFlow"
$BackupRoot  = "D:\Development\Projects\TalentFlow_Backups"
$Timestamp   = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupName  = "TalentFlow_Next_Backup_$Timestamp"
$BackupFolder = Join-Path $BackupRoot $BackupName
$ZipFile = "$BackupFolder.zip"

Write-Host "`n=== TalentFlow Next Backup ===" -ForegroundColor Cyan

if (-not (Test-Path $ProjectPath)) {
    Write-Host "Project folder not found: $ProjectPath" -ForegroundColor Red
    Write-Host "Edit `$ProjectPath at the top of this script if your folder is different."
    Read-Host "Press Enter to exit"
    exit 1
}

New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
New-Item -ItemType Directory -Path $BackupFolder -Force | Out-Null

Write-Host "Copying project files..."
robocopy $ProjectPath $BackupFolder /E /COPY:DAT /DCOPY:DAT /R:2 /W:2 `
    /XD node_modules .angular .venv venv __pycache__ .pytest_cache `
    /XF *.pyc

if ($LASTEXITCODE -ge 8) {
    Write-Host "Project copy failed. Robocopy exit code: $LASTEXITCODE" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host "Creating ZIP archive..."
Compress-Archive -Path (Join-Path $BackupFolder '*') -DestinationPath $ZipFile -CompressionLevel Optimal

if (-not (Test-Path $ZipFile)) {
    throw "ZIP archive was not created."
}

Write-Host "`nProject backup completed:" -ForegroundColor Green
Write-Host $ZipFile

$DoDatabase = Read-Host "`nDo you also want to back up PostgreSQL? (Y/N)"
if ($DoDatabase -match '^(Y|YES)$') {
    $PgDump = Get-Command pg_dump -ErrorAction SilentlyContinue
    if (-not $PgDump) {
        Write-Host "pg_dump was not found. Add PostgreSQL bin folder to PATH, then run again." -ForegroundColor Yellow
    }
    else {
        $DbName = Read-Host "Enter PostgreSQL database name"
        $DbUser = Read-Host "Enter PostgreSQL username (for example postgres)"
        $DbHost = Read-Host "Enter PostgreSQL host (press Enter for localhost)"
        if ([string]::IsNullOrWhiteSpace($DbHost)) { $DbHost = "localhost" }
        $DbPort = Read-Host "Enter PostgreSQL port (press Enter for 5432)"
        if ([string]::IsNullOrWhiteSpace($DbPort)) { $DbPort = "5432" }

        $DbFile = Join-Path $BackupRoot "${DbName}_Backup_${Timestamp}.dump"
        Write-Host "Creating database backup..."
        & pg_dump -h $DbHost -p $DbPort -U $DbUser -F c -b -v -f $DbFile $DbName

        if ($LASTEXITCODE -eq 0 -and (Test-Path $DbFile)) {
            Write-Host "Database backup completed: $DbFile" -ForegroundColor Green
        }
        else {
            Write-Host "Database backup failed. Check the database details and PostgreSQL password." -ForegroundColor Red
        }
    }
}

Write-Host "`n=== Backup process finished ===" -ForegroundColor Cyan
Write-Host "Backup folder: $BackupRoot"
Read-Host "Press Enter to close"
