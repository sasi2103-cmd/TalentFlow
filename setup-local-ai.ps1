$ErrorActionPreference = "Stop"
Write-Host "TalentFlow local AI setup (Ollama + Qwen 2.5 3B)" -ForegroundColor Cyan

$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $ollama) {
    Write-Host "Ollama is not installed or not on PATH." -ForegroundColor Yellow
    Write-Host "Install it from https://ollama.com/download/windows, then reopen PowerShell and run this script again."
    exit 1
}

Write-Host "Downloading Qwen 2.5 3B model. This may take several minutes..."
ollama pull qwen2.5:3b

[Environment]::SetEnvironmentVariable("TALENTFLOW_AI_PROVIDER", "auto", "User")
[Environment]::SetEnvironmentVariable("OLLAMA_MODEL", "qwen2.5:3b", "User")
[Environment]::SetEnvironmentVariable("OLLAMA_BASE_URL", "http://127.0.0.1:11434", "User")

Write-Host ""
Write-Host "Local AI configuration saved for your Windows user." -ForegroundColor Green
Write-Host "Close and reopen PowerShell, then verify with:"
Write-Host "  ollama list"
Write-Host "  Invoke-RestMethod http://localhost:11434/api/tags"
Write-Host ""
Write-Host "TalentFlow will try Ollama first and fall back to local rules if it is unavailable."
