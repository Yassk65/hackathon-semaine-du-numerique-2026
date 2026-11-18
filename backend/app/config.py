"""Chemins du projet. `OUAGA_ROOT` permet de les déplacer (Docker, CI)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("OUAGA_ROOT", Path(__file__).resolve().parents[2]))
PARAMS_DIR = ROOT / "params"
SCENARIOS_DIR = PARAMS_DIR / "scenarios"
DATA_DIR = ROOT / "data"
SNAPSHOTS_DIR = DATA_DIR / "snapshots"
SYNTHETIC_DIR = DATA_DIR / "synthetic"
ZONE_DIR = DATA_DIR / "zone"
OPEN_DIR = DATA_DIR / "open"
CACHE_DIR = DATA_DIR / "cache"
FIXTURES_DIR = ROOT / "tests" / "fixtures"
