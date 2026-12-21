@echo off
setlocal EnableExtensions
title TalentFlow Code and Configuration Backup

set "SOURCE=D:\TalentFlow"
set "BACKUP_DIR=%USERPROFILE%\Documents\TalentFlow_Backups"

if not exist "%SOURCE%\" (
  echo ERROR: Project folder not found: %SOURCE%
  echo Edit SOURCE in this BAT file if your project is elsewhere.
  pause
  exit /b 1
)

if not exist "%BACKUP_DIR%\" mkdir "%BACKUP_DIR%"
for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "STAMP=%%I"
set "STAGE=%TEMP%\TalentFlow_CodeBackup_%STAMP%"
set "ZIP=%BACKUP_DIR%\TalentFlow_Code_Config_%STAMP%.zip"
set "TF_SOURCE=%SOURCE%"
set "TF_STAGE=%STAGE%"
set "TF_ZIP=%ZIP%"

echo Creating code and configuration-only backup...
mkdir "%STAGE%" || goto :failed

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
 "$src=$env:TF_SOURCE; $dst=$env:TF_STAGE; " ^
 "$xd=@('node_modules','.angular','dist','coverage','venv','.venv','__pycache__','.pytest_cache','.mypy_cache','.git','uploads','upload','documents','document','resumes','resume_files','candidate_documents','data','backups','logs','temp','tmp'); " ^
 "$xf=@('.env','*.db','*.sqlite','*.sqlite3','*.pdf','*.doc','*.docx','*.xls','*.xlsx','*.ppt','*.pptx','*.csv','*.jsonl','*.log','*.pyc','*.zip','*.7z','*.rar'); " ^
 "Get-ChildItem -LiteralPath $src -Force | ForEach-Object { $i=$_; if($i.PSIsContainer -and $xd -contains $i.Name){return}; if(-not $i.PSIsContainer -and ($xf | Where-Object {$i.Name -like $_})){return}; $t=Join-Path $dst $i.Name; if($i.PSIsContainer){robocopy $i.FullName $t /E /R:1 /W:1 /XD $xd /XF $xf /NFL /NDL /NJH /NJS /NP | Out-Null} else {Copy-Item -LiteralPath $i.FullName -Destination $t -Force} }; " ^
 "if(Test-Path (Join-Path $src '.env.example')){Copy-Item (Join-Path $src '.env.example') $dst -Force}; " ^
 "if(Test-Path (Join-Path $src 'backend\.env.example')){New-Item -ItemType Directory -Force (Join-Path $dst 'backend')|Out-Null; Copy-Item (Join-Path $src 'backend\.env.example') (Join-Path $dst 'backend') -Force}"

if errorlevel 1 echo WARNING: Review copy output for skipped files.

powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path (Join-Path $env:TF_STAGE '*') -DestinationPath $env:TF_ZIP -CompressionLevel Optimal -Force"
if errorlevel 1 goto :failed

rmdir /s /q "%STAGE%" >nul 2>&1
echo.
echo SUCCESS: %ZIP%
echo Excluded: databases, candidate documents, uploads, .env secrets,
echo node_modules, virtual environments, generated builds and logs.
echo Store this ZIP securely.
pause
exit /b 0

:failed
echo.
echo ERROR: Backup creation failed. Check the project path and permissions.
pause
exit /b 1
