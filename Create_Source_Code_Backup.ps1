
# TalentFlow - Source Code Only Backup
# Excludes resumes, JDs, databases, virtual environments,
# node_modules, secrets, and backup folders.

$ProjectRoot = "D:\TalentFlow"
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupRoot = "D:\TalentFlow_Source_Backups"
$Stage = Join-Path $BackupRoot "TalentFlow_Source_$Timestamp"
$ZipFile = Join-Path $BackupRoot "TalentFlow_Source_$Timestamp.zip"

New-Item -ItemType Directory -Force -Path $Stage | Out-Null

$IncludePaths = @(
    "backend\app",
    "backend\requirements.txt",
    "talentflow-ui\src",
    "talentflow-ui\angular.json",
    "talentflow-ui\package.json",
    "talentflow-ui\package-lock.json",
    "talentflow-ui\tsconfig.json",
    "talentflow-ui\tsconfig.app.json",
    "talentflow-ui\tsconfig.spec.json",
    "talentflow-ui\public",
    "streamlit_reports\app.py",
    "streamlit_reports\requirements.txt",
    "streamlit_reports\run_reports.ps1",
    "start-backend.bat",
    "start-frontend.bat",
    "setup-backend.bat",
    "setup-frontend.bat"
)

foreach ($RelativePath in $IncludePaths) {
    $Source = Join-Path $ProjectRoot $RelativePath

    if (Test-Path $Source) {
        $Destination = Join-Path $Stage $RelativePath
        $DestinationParent = Split-Path $Destination -Parent

        New-Item -ItemType Directory -Force -Path $DestinationParent | Out-Null

        Copy-Item -Path $Source -Destination $Destination -Recurse -Force
        Write-Host "Included: $RelativePath" -ForegroundColor Green
    }
}

# Remove unwanted files/folders from the staged copy
$ExcludeDirectories = @(
    ".venv", "venv", "node_modules", "dist", "build",
    "__pycache__", ".angular", ".pytest_cache",
    "Backup", "backups", "Actual Data", "SOWs",
    "Resumes", "Uploads", "uploads", "temp", "tmp"
)

foreach ($Folder in $ExcludeDirectories) {
    Get-ChildItem -Path $Stage -Directory -Recurse -Force |
        Where-Object { $_.Name -eq $Folder } |
        Remove-Item -Recurse -Force
}

$ExcludeFiles = @(
    ".env", ".secret_key", "*.db", "*.sqlite",
    "*.sqlite3", "*.pyc", "*.log", "*.bak",
    "*.backup", "*.pdf", "*.doc", "*.docx",
    "*.xls", "*.xlsx", "*.zip"
)

Get-ChildItem -Path $Stage -File -Recurse -Force |
    Where-Object {
        $Name = $_.Name
        $ExcludeFiles | Where-Object {
            $Name -like $_
        }
    } |
    Remove-Item -Force

# Create ZIP
Compress-Archive -Path "$Stage\*" -DestinationPath $ZipFile -CompressionLevel Optimal

Write-Host ""
Write-Host "TalentFlow source backup completed!" -ForegroundColor Green
Write-Host "Backup file: $ZipFile" -ForegroundColor Cyan
Write-Host "Staging folder: $Stage" -ForegroundColor Cyan
