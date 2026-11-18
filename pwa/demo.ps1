# Démo locale en une commande (Windows / PowerShell) :
#   .\demo.ps1
# 1) backend : venv + dépendances + .env + base + 3 agents de test, lancé dans une autre fenêtre (port 8000)
# 2) frontend : dépendances + build de production + preview avec service worker (http://localhost:4173)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$py = Join-Path $backend ".venv\Scripts\python.exe"

Write-Host "== Backend ==" -ForegroundColor Green
if (-not (Test-Path $py)) { python -m venv (Join-Path $backend ".venv") }
& $py -m pip install --quiet --disable-pip-version-check -r (Join-Path $backend "requirements.txt")
Start-Process -FilePath $py -ArgumentList "run.py", "--seed" -WorkingDirectory $backend
Start-Sleep -Seconds 3

Write-Host "== Frontend ==" -ForegroundColor Green
Push-Location $frontend
try {
  if (Get-Command pnpm -ErrorAction SilentlyContinue) {
    pnpm install --frozen-lockfile
    Write-Host ""
    Write-Host "PWA : http://localhost:4173   (agents : agent1 / agent2 / superviseur, mot de passe laabal2026)" -ForegroundColor Yellow
    Write-Host "Téléphone : voir README, section « Tester sur un téléphone Android »." -ForegroundColor Yellow
    pnpm demo
  } else {
    npm install
    npm run demo
  }
} finally {
  Pop-Location
}
