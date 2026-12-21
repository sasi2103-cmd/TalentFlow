@echo off
cd /d "%~dp0"
call npm install -g @angular/cli@21
call ng new talentflow-ui --defaults --ssr=false --skip-git
xcopy /E /Y /I frontend\src talentflow-ui\src
del talentflow-ui\src\app\app.html
del talentflow-ui\src\app\app.css
del talentflow-ui\src\app\app.spec.ts
echo.
echo Frontend setup done. If ng new reported an npm error, open talentflow-ui and run: npm install --legacy-peer-deps
pause
