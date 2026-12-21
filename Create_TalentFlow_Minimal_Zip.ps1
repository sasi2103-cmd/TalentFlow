# Create_TalentFlow_Minimal_Zip.ps1
# Packs ONLY the files needed to run TalentFlow on another computer (source code and config).
# It never changes your project; it only reads it and writes one zip file.
#
# Usage (from the TalentFlow folder):
#   Create_TalentFlow_Minimal_Zip.bat                  -> zip on your Desktop
#   Create_TalentFlow_Minimal_Zip.bat -ListOnly        -> only show what would be packed
#   Create_TalentFlow_Minimal_Zip.bat -IncludeSampleData   -> also pack the sample-data folder
#   Create_TalentFlow_Minimal_Zip.bat -IncludeDatabase     -> also pack backend\talentflow.db (your data!)
#
param(
    [string]$ProjectRoot = "",
    [string]$OutputFolder = "",
    [switch]$IncludeSampleData,
    [switch]$IncludeDatabase,
    [switch]$ListOnly
)

$ErrorActionPreference = "Stop"
if (-not $ProjectRoot) { $ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path }
if (-not $OutputFolder) { $OutputFolder = [Environment]::GetFolderPath("Desktop") }
$ProjectRoot = (Resolve-Path $ProjectRoot).Path.TrimEnd('\')

# ---- what is never packed -------------------------------------------------------------
$skipDirs = @('node_modules', '.angular', 'dist', 'coverage', '.git', '.vscode', '.idea', '__pycache__',
              '.pytest_cache', '.mypy_cache', 'venv', 'env', 'uploads', 'upload', 'logs', 'tmp', 'temp')
$skipDirPatterns = @('.venv*', 'backup*', '*.egg-info')
$skipFilePatterns = @('*.bak', '*.backup', '*.orig', '*.old', '*.pyc', '*.log', '*.zip', '*.7z', '*.rar',
                      '*.tmp', '.secret_key', '.env', '*.env', 'Thumbs.db', 'desktop.ini', '*_backup.py', '*_old.py')
$maxFileBytes = 5MB

function Test-SkipDir($name) {
    foreach ($d in $skipDirs) { if ($name -ieq $d) { return $true } }
    foreach ($p in $skipDirPatterns) { if ($name -like $p) { return $true } }
    return $false
}
function Test-SkipFile($name) {
    foreach ($p in $skipFilePatterns) { if ($name -like $p) { return $true } }
    return $false
}

# Walks a folder by hand so skipped folders (node_modules can hold 100,000 files) are never entered.
function Get-ProjectFiles($folder, $recurse) {
    $found = New-Object System.Collections.ArrayList
    $stack = New-Object System.Collections.Stack
    $stack.Push($folder)
    while ($stack.Count -gt 0) {
        $dir = $stack.Pop()
        foreach ($item in (Get-ChildItem -LiteralPath $dir -Force -ErrorAction SilentlyContinue)) {
            if ($item.PSIsContainer) {
                if ($recurse -and -not (Test-SkipDir $item.Name)) { $stack.Push($item.FullName) }
            }
            elseif (-not (Test-SkipFile $item.Name)) {
                [void]$found.Add($item)
            }
        }
    }
    return $found
}

$selected = New-Object System.Collections.ArrayList

# 1. small scripts and notes in the project root (start-backend.bat, setup-*.bat, README ...)
$rootExt = @('.bat', '.cmd', '.ps1', '.md', '.txt')
foreach ($f in @(Get-ProjectFiles $ProjectRoot $false)) {
    if (($rootExt -contains $f.Extension.ToLower()) -and ($f.Length -le 300KB)) { [void]$selected.Add($f) }
}

# 2. backend: Python code, tests and requirements (not the virtual environment, not the database)
$be = Join-Path $ProjectRoot 'backend'
$beExt = @('.py', '.txt', '.md', '.ini', '.toml', '.cfg', '.json', '.yml', '.yaml')
if (Test-Path $be) {
    foreach ($f in @(Get-ProjectFiles $be $true)) {
        if ($beExt -contains $f.Extension.ToLower()) { [void]$selected.Add($f) }
    }
}

# 3. Angular app: everything under src and public, plus the config files in the app root
$ui = Join-Path $ProjectRoot 'talentflow-ui'
$uiRootNames = @('angular.json', 'package.json', 'package-lock.json', '.editorconfig', '.postcssrc.json',
                 'proxy.conf.json', 'README.md')
if (Test-Path $ui) {
    foreach ($f in @(Get-ProjectFiles $ui $true)) {
        $rel = $f.FullName.Substring($ui.Length + 1)
        $top = $rel.Split('\')[0]
        $atRoot = ($rel -notlike '*\*')
        if (($top -ieq 'src') -or ($top -ieq 'public') -or
            ($atRoot -and (($uiRootNames -contains $f.Name) -or ($f.Name -like 'tsconfig*.json')))) {
            [void]$selected.Add($f)
        }
    }
}

# 4. optional extras
if ($IncludeSampleData) {
    $sd = Join-Path $ProjectRoot 'sample-data'
    if (Test-Path $sd) { foreach ($f in @(Get-ProjectFiles $sd $true)) { [void]$selected.Add($f) } }
}
if ($IncludeDatabase) {
    $dbFile = Join-Path $be 'talentflow.db'
    if (Test-Path $dbFile) { [void]$selected.Add((Get-Item -LiteralPath $dbFile -Force)) }
}

# ---- drop anything unexpectedly large -----------------------------------------------------
$tooBig = @($selected | Where-Object { $_.Length -gt $maxFileBytes -and $_.Extension.ToLower() -ne '.db' })
foreach ($f in $tooBig) { $selected.Remove($f) }

# ---- are the files the app needs all there? ------------------------------------------------
$required = @(
    'backend\app\main.py', 'backend\app\auth.py', 'backend\app\interview.py', 'backend\app\matching_engine.py',
    'backend\app\sow_parser.py', 'backend\app\profiles.py', 'backend\app\resume_parser.py', 'backend\requirements.txt',
    'talentflow-ui\package.json', 'talentflow-ui\angular.json', 'talentflow-ui\src\main.ts', 'talentflow-ui\src\index.html',
    'talentflow-ui\src\styles.css', 'talentflow-ui\src\app\app.ts', 'talentflow-ui\src\app\app.config.ts',
    'talentflow-ui\src\app\app.routes.ts', 'talentflow-ui\src\app\api.ts',
    'talentflow-ui\src\app\auth\auth.ts', 'talentflow-ui\src\app\auth\login.ts', 'talentflow-ui\src\app\auth\users.ts',
    'talentflow-ui\src\app\auth\admin.ts', 'talentflow-ui\src\app\auth\portal.ts', 'talentflow-ui\src\app\auth\userbar.ts',
    'talentflow-ui\src\app\auth\vendor.ts', 'talentflow-ui\src\app\auth\submissions.ts',
    'talentflow-ui\src\app\pages\dashboard\dashboard.ts', 'talentflow-ui\src\app\pages\customers\customers.ts',
    'talentflow-ui\src\app\pages\requirements\requirements.ts', 'talentflow-ui\src\app\pages\resumes\resumes.ts',
    'talentflow-ui\src\app\pages\matches\matches.ts', 'talentflow-ui\src\app\pages\resume-fit\resume-fit.ts',
    'talentflow-ui\src\app\pages\library\library.ts', 'talentflow-ui\src\app\pages\interview\interview.ts',
    'start-backend.bat', 'start-frontend.bat', 'setup-backend.bat', 'setup-frontend.bat'
)
$selectedRel = @($selected | ForEach-Object { $_.FullName.Substring($ProjectRoot.Length + 1).ToLower() })
$missing = @($required | Where-Object { $selectedRel -notcontains $_.ToLower() })

# ---- report ----------------------------------------------------------------------------------
$totalBytes = ($selected | Measure-Object -Property Length -Sum).Sum
Write-Host ""
Write-Host ("Project folder : " + $ProjectRoot)
Write-Host ("Files to pack  : " + $selected.Count)
Write-Host ("Size (unzipped): {0:N1} MB" -f ($totalBytes / 1MB))
Write-Host ""
Write-Host "Largest files being packed:"
$selected | Sort-Object Length -Descending | Select-Object -First 6 | ForEach-Object {
    Write-Host ("  {0,8:N0} KB  {1}" -f ($_.Length / 1KB), $_.FullName.Substring($ProjectRoot.Length + 1))
}
if ($tooBig.Count -gt 0) {
    Write-Host ""
    Write-Host "Skipped because they are larger than 5 MB:" -ForegroundColor Yellow
    foreach ($f in $tooBig) { Write-Host ("  {0:N1} MB  {1}" -f ($f.Length / 1MB), $f.FullName.Substring($ProjectRoot.Length + 1)) }
}
if ($missing.Count -gt 0) {
    Write-Host ""
    Write-Host "WARNING - these files the app needs were NOT found in the project:" -ForegroundColor Red
    foreach ($m in $missing) { Write-Host ("  " + $m) -ForegroundColor Red }
    Write-Host "The zip will be created, but the app will not build on another computer until they are added." -ForegroundColor Red
}

if ($ListOnly) {
    Write-Host ""
    Write-Host "Everything that would be packed:"
    foreach ($r in ($selectedRel | Sort-Object)) { Write-Host ("  " + $r) }
    Write-Host ""
    Write-Host "(List only - no zip was created.)"
    return
}

# ---- create the zip (forward slashes inside, so it also opens correctly on any system) -----
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
if (-not (Test-Path $OutputFolder)) { New-Item -ItemType Directory -Force $OutputFolder | Out-Null }
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$zipPath = Join-Path $OutputFolder ("TalentFlow_Code_" + $stamp + ".zip")
$zip = [System.IO.Compression.ZipFile]::Open($zipPath, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    foreach ($f in $selected) {
        $name = $f.FullName.Substring($ProjectRoot.Length + 1).Replace('\', '/')
        $entry = $zip.CreateEntry($name, [System.IO.Compression.CompressionLevel]::Optimal)
        $es = $entry.Open()
        # open with sharing so a file that is open in an editor or in use by the backend can still be read
        $fs = [System.IO.File]::Open($f.FullName, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
        try { $fs.CopyTo($es) } finally { $fs.Dispose(); $es.Dispose() }
    }
    $info = $zip.CreateEntry('_PACKAGE_INFO.txt')
    $sw = New-Object System.IO.StreamWriter($info.Open())
    $sw.WriteLine("TalentFlow code package")
    $sw.WriteLine("Created : " + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
    $sw.WriteLine("From    : " + $ProjectRoot)
    $sw.WriteLine("Files   : " + $selected.Count)
    $sw.WriteLine("Sample data included: " + [bool]$IncludeSampleData)
    $sw.WriteLine("Database included   : " + [bool]$IncludeDatabase)
    if ($missing.Count -gt 0) { $sw.WriteLine("Missing at packing time: " + ($missing -join ', ')) }
    $sw.Dispose()
}
finally { $zip.Dispose() }

# ---- check what was written ---------------------------------------------------------------------
$check = [System.IO.Compression.ZipFile]::OpenRead($zipPath)
$entries = $check.Entries.Count
$check.Dispose()
$zipMb = (Get-Item $zipPath).Length / 1MB
Write-Host ""
Write-Host ("Done. {0} files, zip size {1:N1} MB" -f $entries, $zipMb) -ForegroundColor Green
Write-Host ("Zip file: " + $zipPath)
