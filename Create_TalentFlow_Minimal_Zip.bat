@echo off
rem Packs only the files needed to run TalentFlow. Add -ListOnly to preview, -IncludeSampleData or -IncludeDatabase for extras.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Create_TalentFlow_Minimal_Zip.ps1" %*
echo.
pause
