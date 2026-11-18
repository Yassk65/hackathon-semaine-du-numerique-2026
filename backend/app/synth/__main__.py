"""Génère les jeux synthétiques et les pièges.

    python -m app.synth            # data/synthetic/signalements_synthetiques.geojson
                                   # tests/fixtures/pieges/pieges.geojson (+ pieges_attendus.json)
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from app import config
from app.params.loader import charger
from app.synth.generate import pieges, signalements_synthetiques


def main() -> None:
    params = charger()
    maintenant = datetime.now(UTC).replace(microsecond=0)

    config.SYNTHETIC_DIR.mkdir(parents=True, exist_ok=True)
    cible = config.SYNTHETIC_DIR / "signalements_synthetiques.geojson"
    cible.write_text(json.dumps(signalements_synthetiques(params, maintenant=maintenant), ensure_ascii=False, indent=1),
                     encoding="utf-8")
    print(f"Écrit : {cible}")

    dossier = config.FIXTURES_DIR / "pieges"
    dossier.mkdir(parents=True, exist_ok=True)
    cas = pieges(params, maintenant)
    (dossier / "pieges.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "metadata": {"genere_le": maintenant.isoformat(),
                    "note": "Ordre significatif. Dates relatives à genere_le : régénérer avant usage."},
                    "features": [c["feature"] for c in cas]}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    (dossier / "pieges_attendus.json").write_text(
        json.dumps([{"index": i, "nom": c["nom"], **c["attendu"]} for i, c in enumerate(cas)], ensure_ascii=False,
                   indent=1),
        encoding="utf-8",
    )
    print(f"Écrit : {dossier / 'pieges.geojson'} ({len(cas)} cas)")


if __name__ == "__main__":
    main()
