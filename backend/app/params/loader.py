"""Chargement des paramètres : base.yaml → scénario(s) → surcharges à chaud.

Règles de fusion :
- les dictionnaires sont fusionnés récursivement ;
- les listes et valeurs simples sont REMPLACÉES (pas concaténées) ;
- un scénario peut hériter d'autres scénarios : `herite: [panne_camions, saison_pluies]`
  (appliqués dans l'ordre, puis le scénario lui-même par-dessus).
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

from app import config
from app.params.models import Parametres


class ErreurParametres(ValueError):
    pass


def fusion(base: dict[str, Any], surcharge: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(base)
    for cle, val in surcharge.items():
        if isinstance(val, dict) and isinstance(out.get(cle), dict):
            out[cle] = fusion(out[cle], val)
        else:
            out[cle] = deepcopy(val)
    return out


def _lire(chemin: Path) -> dict[str, Any]:
    if not chemin.exists():
        raise ErreurParametres(f"Fichier introuvable : {chemin}")
    contenu = yaml.safe_load(chemin.read_text(encoding="utf-8")) or {}
    if not isinstance(contenu, dict):
        raise ErreurParametres(f"{chemin.name} doit contenir un dictionnaire YAML")
    return contenu


def lister_scenarios(dossier: Path | None = None) -> list[str]:
    dossier = dossier or config.SCENARIOS_DIR
    return sorted(p.stem for p in dossier.glob("*.yaml"))


def _scenario_brut(nom: str, dossier: Path, pile: tuple[str, ...] = ()) -> dict[str, Any]:
    if nom in pile:
        raise ErreurParametres(f"Héritage circulaire : {' → '.join((*pile, nom))}")
    brut = _lire(dossier / f"{nom}.yaml")
    parents = brut.pop("herite", []) or []
    if isinstance(parents, str):
        parents = [parents]
    cumul: dict[str, Any] = {}
    for parent in parents:
        cumul = fusion(cumul, _scenario_brut(parent, dossier, (*pile, nom)))
    return fusion(cumul, brut)


def dict_effectif(
    scenario: str | None = None,
    surcharges: dict[str, Any] | None = None,
    params_dir: Path | None = None,
    avec_reglages: bool = True,
    reglages: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """base.yaml → réglages de la mairie (params/reglages_mairie.yaml) → scénario → surcharges à chaud."""
    defaut = params_dir is None
    params_dir = params_dir or config.PARAMS_DIR
    effectif = _lire(params_dir / "base.yaml")
    if defaut and avec_reglages:
        from app.params import reglages as rg

        r = reglages if reglages is not None else rg.lire()
        if r:
            effectif = fusion(effectif, r)
    if scenario:
        effectif = fusion(effectif, _scenario_brut(scenario, params_dir / "scenarios"))
    if surcharges:
        effectif = fusion(effectif, surcharges)
    return effectif


def charger(
    scenario: str | None = None,
    surcharges: dict[str, Any] | None = None,
    params_dir: Path | None = None,
    reglages: dict[str, Any] | None = None,
) -> Parametres:
    """Paramètres effectifs validés. Lève une erreur lisible si une valeur est invalide."""
    from pydantic import ValidationError

    brut = dict_effectif(scenario, surcharges, params_dir, reglages=reglages)
    try:
        return Parametres.model_validate(brut)
    except ValidationError as e:
        lignes = [f"- {'.'.join(str(x) for x in err['loc'])} : {err['msg']}" for err in e.errors()]
        raise ErreurParametres("Paramètres invalides :\n" + "\n".join(lignes)) from e
