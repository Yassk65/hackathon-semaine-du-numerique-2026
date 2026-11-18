#!/usr/bin/env bash
# Démo locale en une commande (Linux / macOS) : ./demo.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT/backend"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
.venv/bin/python run.py --seed &
BACK=$!
trap 'kill $BACK 2>/dev/null || true' EXIT
sleep 3
cd "$ROOT/frontend"
if command -v pnpm >/dev/null; then pnpm install --frozen-lockfile; RUN="pnpm"; else npm install; RUN="npm run"; fi
echo
echo "PWA : http://localhost:4173   (agents : agent1 / agent2 / superviseur, mot de passe laabal2026)"
$RUN demo
