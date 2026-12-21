@echo off
setlocal
set "ROOT=%~dp0"
if not exist "%ROOT%talentflow-ui" (
  echo ERROR: Could not find talentflow-ui folder.
  echo Place this BAT file in D:\TalentFlow and run it there.
  pause
  exit /b 1
)
set "OUT=%ROOT%TalentFlow_Required_Files.zip"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
 "$root='%ROOT%'; $rel=@('talentflow-ui\src\app\pages\resumes\resumes.ts','talentflow-ui\src\app\pages\requirements\requirements.ts','talentflow-ui\src\app\api.ts','talentflow-ui\src\styles.css','talentflow-ui\angular.json','talentflow-ui\package.json','backend\app\main.py','backend\app\database.py'); $paths=@(); foreach($f in $rel){$p=Join-Path $root $f; if(Test-Path -LiteralPath $p -PathType Leaf){$paths+= $p}else{Write-Host ('SKIP missing: '+$f) -ForegroundColor Yellow}}; if($paths.Count -eq 0){Write-Error 'No project files found'; exit 2}; $out=Join-Path $root 'TalentFlow_Required_Files.zip'; if(Test-Path $out){Remove-Item $out -Force}; Compress-Archive -LiteralPath $paths -DestinationPath $out -Force; Write-Host ('Created: '+$out) -ForegroundColor Green; Write-Host ('Files included: '+$paths.Count)"
if errorlevel 1 (
  echo ZIP creation failed. Check the folder location and PowerShell.
  pause
  exit /b 1
)
echo.
echo ZIP created successfully:
echo %OUT%
pause
