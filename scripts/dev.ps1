# Start ClipForge AI (JhatCut) local backend + Next.js dev server on Windows PowerShell
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  Write-Host "Created .env from .env.example"
}

Write-Host "Running Alembic migrations..."
Push-Location "backend"
& ".\.venv\Scripts\alembic.exe" upgrade head
Pop-Location

Write-Host "Starting FastAPI backend on http://127.0.0.1:8000 ..."
$backendProc = Start-Process -FilePath "$Root\backend\.venv\Scripts\python.exe" `
  -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload" `
  -WorkingDirectory "$Root\backend" `
  -PassThru

try {
  Write-Host "Starting Next.js frontend on http://127.0.0.1:3000 ..."
  npm run dev
} finally {
  if ($backendProc -and -not $backendProc.HasExited) {
    Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
  }
}
