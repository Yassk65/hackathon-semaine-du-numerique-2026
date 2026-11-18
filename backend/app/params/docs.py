"""Inventaire documenté des paramètres + génération de params/SCHEMA.md.

    python -m app.params.docs            # régénère params/SCHEMA.md
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel

from app import config
from app.domain import StatutParametre
from app.params.loader import charger
from app.params.models import Parametres


def _est_modele(annotation: Any) -> bool:
    return isinstance(annotation, type) and issubclass(annotation, BaseModel)


def inventaire(params: Parametres) -> list[dict[str, Any]]:
    """Une ligne par paramètre feuille : chemin, valeur, unité, source, statut, description."""
    confirmes = set(params.meta.confirmes)
    lignes: list[dict[str, Any]] = []

    def parcourir(modele: BaseModel, prefixe: str) -> None:
        for nom, champ in type(modele).model_fields.items():
            chemin = f"{prefixe}{nom}"
            valeur = getattr(modele, nom)
            extra = champ.json_schema_extra if isinstance(champ.json_schema_extra, dict) else {}
            if _est_modele(champ.annotation) and not extra:  # section → on descend ; Site documenté → feuille
                parcourir(valeur, chemin + ".")
                continue
            statut = extra.get("statut", StatutParametre.PROVISOIRE.value)
            if chemin in confirmes or any(chemin.startswith(c + ".") for c in confirmes):
                statut = StatutParametre.CONFIRME.value
            lignes.append(
                {
                    "chemin": chemin,
                    "valeur": _jsonable(valeur),
                    "unite": extra.get("unite", ""),
                    "source": extra.get("source", ""),
                    "statut": statut,
                    "description": champ.description or "",
                }
            )

    parcourir(params, "")
    return lignes


def _jsonable(v: Any) -> Any:
    if isinstance(v, BaseModel):
        return v.model_dump(mode="json")
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {str(getattr(k, "value", k)): _jsonable(x) for k, x in v.items()}
    return getattr(v, "value", v)


def _cellule(v: Any) -> str:
    texte = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    if len(texte) > 80:
        texte = texte[:77] + "…"
    return texte.replace("|", "\\|")


def generer_markdown() -> str:
    params = charger()
    lignes = inventaire(params)
    out = [
        "# Paramètres — documentation générée",
        "",
        "> Fichier généré par `python -m app.params.docs` à partir de `backend/app/params/models.py`",
        "> et des valeurs de `params/base.yaml`. Ne pas éditer à la main.",
        ">",
        "> **Statut `provisoire` = à confirmer avec la mairie.** Pour confirmer un paramètre, ajouter",
        "> son chemin dans `meta.confirmes` de `base.yaml`.",
        "",
    ]
    section = None
    for l in lignes:
        racine = l["chemin"].split(".")[0]
        if racine != section:
            section = racine
            out += ["", f"## `{section}`", "", "| Paramètre | Valeur | Unité | Statut | Source | Description |",
                    "|---|---|---|---|---|---|"]
        out.append(
            f"| `{l['chemin']}` | {_cellule(l['valeur'])} | {_cellule(l['unite'])} | {l['statut']} "
            f"| {_cellule(l['source'])} | {_cellule(l['description'])} |"
        )
    out += ["", "## Scénarios", "", ("Surcharges dans `params/scenarios/` (fusion récursive, listes remplacées, "
                                     "héritage via `herite: [...]`)."), ""]
    from app.params.loader import lister_scenarios

    out += [f"- `{s}`" for s in lister_scenarios()]
    return "\n".join(out) + "\n"


def main() -> None:
    cible = config.PARAMS_DIR / "SCHEMA.md"
    cible.write_text(generer_markdown(), encoding="utf-8")
    print(f"Écrit : {cible}")


if __name__ == "__main__":
    main()
