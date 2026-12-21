$ErrorActionPreference = "Stop"
$ProjectRoot = "D:\TalentFlow"
$AppDir = Join-Path $ProjectRoot "backend\app"
$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupDir = Join-Path $ProjectRoot "backups\ollama_jd_ai_$Stamp"
if (-not (Test-Path (Join-Path $AppDir "main.py"))) { throw "Cannot find $AppDir\main.py. Stop; no files changed." }
if (-not (Test-Path (Join-Path $AppDir "local_ai.py"))) { throw "Cannot find $AppDir\local_ai.py. Stop; no files changed." }
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
Copy-Item (Join-Path $AppDir "main.py") (Join-Path $BackupDir "main.py")
Copy-Item (Join-Path $AppDir "local_ai.py") (Join-Path $BackupDir "local_ai.py")
Copy-Item (Join-Path $PSScriptRoot "main.py") (Join-Path $AppDir "main.py") -Force
Copy-Item (Join-Path $PSScriptRoot "local_ai.py") (Join-Path $AppDir "local_ai.py") -Force
Write-Host "Updated main.py and local_ai.py. Backup: $BackupDir" -ForegroundColor Green
Write-Host "No database file was modified. semantic_judge.py was not changed."
Write-Host "Restart backend from D:\TalentFlow\backend with: python -m uvicorn app.main:app --reload"
