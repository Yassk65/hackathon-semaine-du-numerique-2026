"""Exporte les JSON Schema du contrat vers docs/contrat/.

    python -m app.ingest.export_schema
"""

from __future__ import annotations

import json

from app import config
from app.ingest import schema as s

SORTIES = {
    "signalement.schema.json": s.SignalementFeature,
    "reponse_signalement.schema.json": s.ReponseSignalement,
    "reponse_erreur.schema.json": s.ReponseErreur,
    "reponse_lot.schema.json": s.ReponseLot,
    "config_terrain.schema.json": s.ConfigTerrain,
}


def main() -> None:
    dossier = config.ROOT / "docs" / "contrat"
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, modele in SORTIES.items():
        schema = modele.model_json_schema()
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        (dossier / nom).write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Écrit : docs/contrat/{nom}")


if __name__ == "__main__":
    main()
