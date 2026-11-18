"""Réglages de la mairie : valeurs modifiées depuis le tableau de bord, par-dessus les hypothèses de base.yaml.

    base.yaml (hypothèses documentées, versionnées)  →  params/reglages_mairie.yaml (valeurs saisies)  →  scénario

- Seules quelques sections sont modifiables par cette voie (flotte, coûts, budget) : la liste est FERMÉE.
- Toute modification est VALIDÉE (modèle Pydantic complet) avant d'être écrite : une saisie incohérente
  (capacité négative, plus de camions en panne que de camions…) est refusée avec un message lisible.
- Chaque enregistrement est tracé (auteur, date, motif, avant/après) dans data/journal_parametres.jsonl.
- Une valeur peut être marquée « confirmée par la mairie » (meta.confirmes) ; les autres restent des hypothèses.
- « Revenir aux hypothèses » supprime le fichier de réglages (tracé lui aussi).
- Les tests ignorent ces réglages (variable OUAGA_REGLAGES=0) pour rester reproductibles.
"""

from __future__ import annotations

import json
import os
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

import yaml

from app import config

FICHIER = "reglages_mairie.yaml"
JOURNAL = "journal_parametres.jsonl"
# Chemins modifiables depuis l'interface (et chemins « confirmables »).
SECTIONS = {
    "flotte": ("types", "taux_panne_journalier", "heures_service", "vitesse_moyenne_kmh", "duree_service_point_min",
               "duree_dechargement_min", "location_capacite_t", "location_cout_jour_fcfa"),
    "budget": ("mensuel_fcfa",),
}
CHAMPS_TYPE = ("type", "nombre", "en_panne", "capacite_t", "cout_km_fcfa", "cout_jour_fcfa")
CONFIRMABLES = tuple(f"{s}.{c}" for s, cs in SECTIONS.items() for c in cs)


def actifs() -> bool:
    return os.environ.get("OUAGA_REGLAGES", "1") != "0"


def chemin_fichier():
    return config.PARAMS_DIR / FICHIER


def lire() -> dict[str, Any]:
    f = chemin_fichier()
    if not actifs() or not f.exists():
        return {}
    contenu = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    return contenu if isinstance(contenu, dict) else {}


def _extraire(brut: dict[str, Any]) -> dict[str, Any]:
    """Garde uniquement les champs modifiables (liste fermée)."""
    out: dict[str, Any] = {}
    for section, champs in SECTIONS.items():
        if isinstance(brut.get(section), dict):
            sel = {c: deepcopy(brut[section][c]) for c in champs if c in brut[section]}
            if "types" in sel:
                sel["types"] = [{k: t[k] for k in CHAMPS_TYPE if k in t} for t in sel["types"]]
            if sel:
                out[section] = sel
    return out


def journal(limite: int = 30) -> list[dict[str, Any]]:
    f = config.DATA_DIR / JOURNAL
    if not f.exists():
        return []
    lignes = f.read_text(encoding="utf-8").splitlines()[-limite:]
    return [json.loads(x) for x in reversed(lignes) if x.strip()]


def _tracer(entree: dict[str, Any]) -> None:
    f = config.DATA_DIR / JOURNAL
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a", encoding="utf-8") as sortie:
        sortie.write(json.dumps(entree, ensure_ascii=False) + "\n")


def _par_type(d: dict) -> dict:
    """La liste des types de camions devient un dictionnaire par type : l'historique dit « flotte.types.ampliroll.nombre »."""
    d = deepcopy(d)
    f = d.get("flotte")
    if isinstance(f, dict) and isinstance(f.get("types"), list):
        f["types"] = {t.get("type", str(i)): t for i, t in enumerate(f["types"])}
    return d


def _differences(avant: dict, apres: dict, prefixe: str = "") -> list[dict[str, Any]]:
    if not prefixe:
        avant, apres = _par_type(avant), _par_type(apres)
    diff = []
    for cle in sorted(set(avant) | set(apres)):
        a, b = avant.get(cle), apres.get(cle)
        chemin = f"{prefixe}{cle}"
        if isinstance(a, dict) and isinstance(b, dict):
            diff += _differences(a, b, chemin + ".")
        elif a != b:
            diff.append({"chemin": chemin, "avant": a, "apres": b})
    return diff


def enregistrer(valeurs: dict[str, Any], confirmes: list[str], auteur: str, motif: str) -> dict[str, Any]:
    """Valide puis écrit les réglages. Lève ErreurParametres (message lisible) si la saisie est incohérente."""
    from app.params.loader import ErreurParametres, charger, dict_effectif

    if len(motif.strip()) < 3:
        raise ErreurParametres("Indiquez le motif de la modification (3 caractères minimum).")
    inconnus = [c for c in confirmes if c not in CONFIRMABLES]
    if inconnus:
        raise ErreurParametres(f"Chemins non confirmables : {', '.join(inconnus)}")
    nouveaux = _extraire(valeurs)
    base_conf = (dict_effectif(avec_reglages=False).get("meta") or {}).get("confirmes") or []
    reglages = {**nouveaux, "meta": {"confirmes": sorted(set(base_conf) | set(confirmes))}}
    effectif_avant = _extraire(dict_effectif())
    charger(surcharges=None, reglages=reglages)  # validation complète AVANT écriture
    chemin_fichier().write_text(
        "# Réglages saisis depuis le tableau de bord (par-dessus params/base.yaml). Ne pas éditer à la main :\n"
        "# utiliser la page « Flotte et coûts ». Historique : data/journal_parametres.jsonl\n"
        + yaml.safe_dump(reglages, allow_unicode=True, sort_keys=False), encoding="utf-8")
    _tracer({"date": datetime.now(UTC).isoformat(), "auteur": auteur, "action": "modification", "motif": motif.strip(),
             "differences": _differences(effectif_avant, nouveaux), "confirmes": sorted(confirmes)})
    return reglages


def reinitialiser(auteur: str, motif: str) -> None:
    from app.params.loader import dict_effectif

    avant = _extraire(dict_effectif())
    f = chemin_fichier()
    if f.exists():
        f.unlink()
    _tracer({"date": datetime.now(UTC).isoformat(), "auteur": auteur, "action": "retour aux hypothèses",
             "motif": motif.strip() or "Retour aux hypothèses de base.yaml",
             "differences": _differences(avant, _extraire(dict_effectif()))})
