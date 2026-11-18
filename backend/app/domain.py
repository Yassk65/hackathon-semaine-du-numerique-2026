"""Vocabulaire commun à tout le projet.

Principe n°1 du plan : chaque donnée porte son origine, visible partout.
"""

from __future__ import annotations

from enum import StrEnum


class Origine(StrEnum):
    """D'où vient une donnée. Affichée sur la carte, dans les tableaux et les exports."""

    SYNTHETIQUE = "synthetique"  # générée pour la démonstration
    ESTIMEE = "estimee"  # calculée ou prédite à partir d'autres sources (bâti, modèles IA…)
    TERRAIN = "terrain"  # observée et saisie sur le terrain


class StatutParametre(StrEnum):
    PROVISOIRE = "provisoire"  # « à confirmer avec la mairie »
    CONFIRME = "confirme"


class StatutSignalement(StrEnum):
    """Circuit : REÇU → À VÉRIFIER → CONFIRMÉ / FUSIONNÉ / REJETÉ."""

    RECU = "recu"
    A_VERIFIER = "a_verifier"
    CONFIRME = "confirme"
    FUSIONNE = "fusionne"
    REJETE = "rejete"


class TypeDepot(StrEnum):
    MENAGER = "menager"
    PLASTIQUES = "plastiques"
    GRAVATS = "gravats"
    VEGETAUX = "vegetaux"
    MIXTE = "mixte"
    AUTRE = "autre"


class Volume(StrEnum):
    """Volume estimé à l'œil, choisi par pictogramme dans la PWA.

    La correspondance en m³ est un paramètre (`signalements.volume_m3`).
    """

    SAC = "sac"
    BROUETTE = "brouette"
    CHARRETTE = "charrette"
    CAMION = "camion"


class Saison(StrEnum):
    SECHE = "seche"
    PLUIES = "pluies"
