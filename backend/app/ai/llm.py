"""Appel à Claude avec sortie structurée (JSON Schema), pour les fonctions IA « texte → données ».

Principe du projet : l'IA assiste, elle ne décide pas, et tout a un repli. Si Claude n'est pas disponible
(pas d'identifiants, réseau coupé, refus, réponse invalide), l'appelant utilise ses règles locales et
l'interface l'indique.

Identifiants : ceux du SDK Anthropic (ANTHROPIC_API_KEY, ou profil `ant auth login`). OUAGA_IA_LLM=0 coupe
l'appel (démo hors ligne garantie).
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

MODELE = "claude-opus-5-5"
DELAI_S = 25.0
T = TypeVar("T", bound=BaseModel)
journal = logging.getLogger("ia.llm")


def disponible() -> bool:
    """Vrai si un appel à Claude a une chance d'aboutir (interrupteur + identifiants présents)."""
    if os.environ.get("OUAGA_IA_LLM", "1") == "0":
        return False
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return (Path.home() / ".config" / "anthropic").exists()  # profil `ant auth login`


def structurer(systeme: str, consigne: str, schema: dict[str, Any], modele: type[T]) -> tuple[T | None, str]:
    """Une requête, une réponse JSON conforme au schéma, validée par le modèle Pydantic.

    Renvoie (objet, "") ou (None, raison) — jamais d'exception : l'appelant bascule sur ses règles.
    """
    if not disponible():
        return None, "Claude non configuré (ANTHROPIC_API_KEY absente) : règles locales"
    try:
        import anthropic
    except ImportError:
        return None, "SDK anthropic non installé : règles locales"

    client = anthropic.Anthropic(timeout=DELAI_S, max_retries=1)
    try:
        reponse = client.beta.messages.create(
            model=MODELE,
            max_tokens=4000,
            system=systeme,
            messages=[{"role": "user", "content": consigne}],
            # Effort bas : extraction courte, la réponse doit arriver en quelques secondes devant le jury.
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            # En cas de refus du modèle principal, l'API relance la même requête sur un modèle de repli.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        return None, "Clé Claude refusée : règles locales"
    except anthropic.RateLimitError:
        return None, "Claude saturé (quota) : règles locales"
    except anthropic.APIStatusError as e:
        journal.warning("Claude : erreur HTTP %s", e.status_code)
        return None, f"Claude indisponible (HTTP {e.status_code}) : règles locales"
    except anthropic.APIConnectionError:
        return None, "Réseau indisponible pour Claude : règles locales"

    if reponse.stop_reason == "refusal":
        return None, "Claude a décliné la demande : règles locales"
    if reponse.stop_reason == "max_tokens":
        return None, "Réponse de Claude tronquée : règles locales"
    texte = next((b.text for b in reponse.content if b.type == "text"), "")
    try:
        return modele.model_validate(json.loads(texte)), ""
    except (json.JSONDecodeError, ValidationError) as e:
        journal.warning("Claude : réponse non conforme (%s)", e)
        return None, "Réponse de Claude non conforme : règles locales"


def schema_strict(modele: type[BaseModel]) -> dict[str, Any]:
    """Schéma JSON du modèle Pydantic, rendu compatible avec les sorties structurées (objets fermés,
    toutes les propriétés requises, valeurs par défaut retirées)."""
    schema = modele.model_json_schema()

    def fermer(noeud: Any) -> None:
        if isinstance(noeud, dict):
            noeud.pop("default", None)
            noeud.pop("title", None)
            if noeud.get("type") == "object" and "properties" in noeud:
                noeud["additionalProperties"] = False
                noeud["required"] = list(noeud["properties"])
            for v in noeud.values():
                fermer(v)
        elif isinstance(noeud, list):
            for v in noeud:
                fermer(v)

    fermer(schema)
    return schema
