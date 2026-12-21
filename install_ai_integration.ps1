# TalentFlow integrated local-AI deployment
# Run from PowerShell. Update $ProjectRoot if your project is in another location.
$ErrorActionPreference = "Stop"
$ProjectRoot = "D:\TalentFlow"
$AppDir = Join-Path $ProjectRoot "backend\app"
$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupDir = Join-Path $ProjectRoot "backups\ai_integration_$Stamp"

if (-not (Test-Path $AppDir)) {
    throw "Cannot find $AppDir. Confirm the TalentFlow project path before running."
}

New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

$Files = @("main.py", "local_ai.py", "semantic_judge.py")
foreach ($File in $Files) {
    $Target = Join-Path $AppDir $File
    if (Test-Path $Target) {
        Copy-Item $Target (Join-Path $BackupDir $File) -Force
        Write-Host "Backed up $File"
    } elseif ($File -ne "local_ai.py" -and $File -ne "semantic_judge.py") {
        throw "Required active file not found: $Target"
    }
}

Copy-Item (Join-Path $PSScriptRoot "main.py") (Join-Path $AppDir "main.py") -Force
Copy-Item (Join-Path $PSScriptRoot "local_ai.py") (Join-Path $AppDir "local_ai.py") -Force
Copy-Item (Join-Path $PSScriptRoot "semantic_judge.py") (Join-Path $AppDir "semantic_judge.py") -Force

# Keep all candidate/requirement data. The app performs only additive ALTER TABLE migration
# for requirements.analysis_json at startup; this script never deletes or recreates the DB.
Write-Host ""
Write-Host "Integrated files deployed. Backup: $BackupDir" -ForegroundColor Green
Write-Host "Next: verify Ollama and run the backend checks below."
