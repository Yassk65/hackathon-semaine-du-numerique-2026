# Démo intégrée en une commande (Windows / PowerShell), depuis la racine du dépôt :
#
#   .\demo.ps1                      # lance tout
#   .\demo.ps1 -Reinitialiser       # repart d'une base de démo propre (données synthétiques + plan de référence)
#   .\demo.ps1 -SansPwa             # plateforme et tableau de bord seulement
#
# Services : plateforme :8000 (pont PWA automatique toutes les 10 s), tableau de bord :5173,
#            backend PWA :8001, PWA :4173 (agents : agent1 / agent2 / superviseur, mot de passe laabal2026).
# Chaque serveur s'ouvre dans sa propre fenêtre ; fermez-les pour tout arrêter.
param(
  [switch]$Reinitialiser,
  [switch]$SansPwa
)
$ErrorActionPreference = "Stop"
$racine = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $racine "backend"
$py = Join-Path $backend ".venv\Scripts\python.exe"

function Titre($texte) { Write-Host "`n== $texte ==" -ForegroundColor Green }

function Attendre-Url($url, $secondes = 60) {
  $fin = (Get-Date).AddSeconds($secondes)
  while ((Get-Date) -lt $fin) {
    try { Invoke-RestMethod -Uri $url -TimeoutSec 3 | Out-Null; return $true } catch { Start-Sleep -Milliseconds 700 }
  }
  return $false
}

# ---------------------------------------------------------------- plateforme
Titre "Plateforme (API :8000)"
if (-not (Test-Path $py)) {
  python -m venv (Join-Path $backend ".venv")
  & $py -m pip install --quiet --disable-pip-version-check -e "$backend[dev,geo,optim,sim,ia]"
}
if (-not (Get-ChildItem (Join-Path $racine "data\snapshots") -Filter "routes_*.graphml" -ErrorAction SilentlyContinue)) {
  Write-Host "Réseau routier OSM absent : lancez d'abord  cd backend; .venv\Scripts\python ..\data\prepare\fetch_osm.py" -ForegroundColor Red
  exit 1
}
if ($Reinitialiser) {
  Write-Host "Base de démo remise à zéro (data\ouaga.sqlite)." -ForegroundColor Yellow
  Remove-Item (Join-Path $racine "data\ouaga.sqlite*") -ErrorAction SilentlyContinue
  Push-Location $backend; & $py -m app.synth; Pop-Location
}
$env:OUAGA_PONT_PWA_AUTO = "10"
Start-Process -FilePath $py -ArgumentList "-m", "uvicorn", "app.main:app", "--port", "8000" -WorkingDirectory $backend
Remove-Item Env:\OUAGA_PONT_PWA_AUTO
if (-not (Attendre-Url "http://127.0.0.1:8000/api/sante")) { Write-Host "La plateforme ne répond pas." -ForegroundColor Red; exit 1 }

Titre "Comptes du tableau de bord"
if ($Reinitialiser -or -not (Test-Path (Join-Path $racine "data\comptes_demo.txt"))) {
  Push-Location $backend; & $py -m app.auth demo; Pop-Location
} else {
  Write-Host "Comptes existants : voir data\comptes_demo.txt (relancer avec -Reinitialiser pour de nouveaux mots de passe)"
}
$admin = (Get-Content (Join-Path $racine "data\comptes_demo.txt") | Where-Object { $_ -match '^admin\s' }) -split '\s+'
$session = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/auth/connexion" -ContentType "application/json" `
  -Body (@{ identifiant = "admin"; mot_de_passe = $admin[2] } | ConvertTo-Json)
$auth = @{ Authorization = "Bearer $($session.jeton)" }

if ($Reinitialiser) {
  Titre "Données de démo"
  $fichier = Join-Path $racine "data\synthetic\signalements_synthetiques.geojson"
  $bilan = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/import?source=signalements_synthetiques.geojson" `
    -ContentType "application/geo+json" -Body ([IO.File]::ReadAllBytes($fichier)) -TimeoutSec 120 -Headers $auth
  Write-Host "Signalements synthétiques importés : $($bilan.total)"
  Write-Host "Calcul du plan de référence (≈ 15 s)…"
  $plan = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/plan/calculer" -ContentType "application/json" `
    -Body '{"scenario": "reference"}' -TimeoutSec 120 -Headers $auth
  Write-Host "Plan n°$($plan.id) : $($plan.indicateurs.points) points, $($plan.indicateurs.collecte_t_j) t/jour, $($plan.duree_s) s"
}

# ---------------------------------------------------------------- tableau de bord
Titre "Tableau de bord (:5173)"
$dashboard = Join-Path $racine "apps\dashboard"
if (-not (Test-Path (Join-Path $dashboard "node_modules"))) { Push-Location $dashboard; npm install; Pop-Location }
Start-Process -FilePath "cmd.exe" -ArgumentList "/k", "npm run dev" -WorkingDirectory $dashboard

# ---------------------------------------------------------------- PWA terrain
if (-not $SansPwa) {
  Titre "PWA terrain (backend :8001, application :4173)"
  $pwaBackend = Join-Path $racine "pwa\backend"
  $pwaPy = Join-Path $pwaBackend ".venv\Scripts\python.exe"
  if (-not (Test-Path $pwaPy)) {
    python -m venv (Join-Path $pwaBackend ".venv")
    & $pwaPy -m pip install --quiet --disable-pip-version-check -r (Join-Path $pwaBackend "requirements.txt")
  }
  $env:PORT = "8001"
  Start-Process -FilePath $pwaPy -ArgumentList "run.py", "--seed" -WorkingDirectory $pwaBackend
  Remove-Item Env:\PORT
  [void](Attendre-Url "http://127.0.0.1:8001/api/health")

  $pwaFront = Join-Path $racine "pwa\frontend"
  $env:API_PROXY_TARGET = "http://127.0.0.1:8001"
  if (Get-Command pnpm -ErrorAction SilentlyContinue) {
    Start-Process -FilePath "cmd.exe" -ArgumentList "/k", "pnpm install --frozen-lockfile && pnpm demo" -WorkingDirectory $pwaFront
  } else {
    Start-Process -FilePath "cmd.exe" -ArgumentList "/k", "npm install && npm run demo" -WorkingDirectory $pwaFront
  }
  Remove-Item Env:\API_PROXY_TARGET
}

Titre "Prêt"
Write-Host "Tableau de bord : http://localhost:5173" -ForegroundColor Yellow
Write-Host "Comptes         : data\comptes_demo.txt (admin, mairie, laabal, jury)" -ForegroundColor Yellow
Write-Host "API (doc)       : http://localhost:8000/docs" -ForegroundColor Yellow
if (-not $SansPwa) {
  Write-Host "PWA terrain     : http://localhost:4173   (agent1 / laabal2026)" -ForegroundColor Yellow
  Write-Host "Pont PWA -> plateforme : automatique toutes les 10 s" -ForegroundColor Yellow
}
Write-Host "Répétition de l'épreuve : cd backend; .venv\Scripts\python ..\data\prepare\repetition_jury.py" -ForegroundColor Yellow
