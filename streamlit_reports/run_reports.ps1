$ErrorActionPreference = 'Stop'
$reportDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path (Split-Path -Parent $reportDir) 'backend'
$dbPath = Join-Path $backendDir 'talentflow.db'
if (-not (Test-Path $dbPath)) { throw "TalentFlow database not found: $dbPath" }
python -m pip install -r (Join-Path $reportDir 'requirements.txt')
$env:TALENTFLOW_DB_PATH = $dbPath
python -m streamlit run (Join-Path $reportDir 'app.py') --server.address 127.0.0.1 --server.port 8501
