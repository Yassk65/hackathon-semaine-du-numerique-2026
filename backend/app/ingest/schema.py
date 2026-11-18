"""Contrat d'échange des signalements (PWA terrain ↔ API, imports GeoJSON).

Référence humaine : docs/CONTRAT_PWA_API.md. Toute modification ici doit y être
reportée, puis régénérer docs/contrat/*.schema.json :

    python -m app.ingest.export_schema
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain import Origine, StatutSignalement, TypeDepot, Volume

SCHEMA_VERSION = 1


class Motif(StrEnum):
    """Codes stables des motifs de rejet / mise en attente (affichés traduits côté interface)."""

    # Rejets techniques (HTTP 422, le signalement n'est pas enregistré)
    CHAMP_INVALIDE = "CHAMP_INVALIDE"
    GEOMETRIE_INVALIDE = "GEOMETRIE_INVALIDE"
    VERSION_SCHEMA = "VERSION_SCHEMA"
    # Rejets métier (enregistrés avec statut `rejete`, traçables)
    HORS_PERIMETRE = "HORS_PERIMETRE"
    DATE_FUTURE = "DATE_FUTURE"
    TROP_ANCIEN = "TROP_ANCIEN"
    TYPE_NON_AUTORISE = "TYPE_NON_AUTORISE"
    # Mises « à vérifier » (enregistrés, jamais utilisés par l'optimiseur sans décision Laabal)
    GPS_IMPRECIS = "GPS_IMPRECIS"
    DOUBLON_PROBABLE = "DOUBLON_PROBABLE"
    VITESSE_IMPOSSIBLE = "VITESSE_IMPOSSIBLE"
    INONDATION_APPAREIL = "INONDATION_APPAREIL"
    PHOTO_REPETEE = "PHOTO_REPETEE"
    # Conflit d'idempotence (HTTP 409)
    CONFLIT_ID = "CONFLIT_ID"


class Floutage(BaseModel):
    """Compte rendu du floutage fait SUR LE TÉLÉPHONE (aucune donnée d'image ici)."""

    model_config = ConfigDict(extra="forbid")

    detection_ok: bool = Field(..., description="Faux si le détecteur a échoué (alors pas de photo envoyée).")
    visages: int = Field(0, ge=0, description="Zones de visage floutées automatiquement.")
    plaques: int = Field(0, ge=0, description="Zones de plaque floutées automatiquement.")
    zones_manuelles: int = Field(0, ge=0, description="Zones floutées à la main par l'utilisateur.")


class PhotoMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$", description="SHA-256 (hex minuscule) du JPEG flouté envoyé.")
    largeur: int = Field(..., gt=0, le=4096)
    hauteur: int = Field(..., gt=0, le=4096)
    octets: int = Field(..., gt=0, le=3_000_000)
    floutage: Floutage


class ProprietesSignalement(BaseModel):
    """Champs `properties` d'un signalement envoyé par la PWA ou importé."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = Field(..., description="Version du contrat. Toujours 1 pour l'instant.")
    id: UUID = Field(..., description="UUID v4 généré sur le téléphone à la création. Clé d'idempotence.")
    cree_le: datetime = Field(..., description="Horodatage de la capture (ISO 8601 AVEC fuseau, ex. 2026-11-18T09:30:00Z).")
    appareil: UUID = Field(..., description="Identifiant anonyme de l'installation (UUID v4 tiré au 1er lancement).")
    equipe: str | None = Field(None, max_length=60, description="Nom de l'équipe de collecte (facultatif).")
    type_depot: TypeDepot
    volume: Volume
    precision_m: float = Field(..., gt=0, le=100_000, description="Précision GPS rapportée par le navigateur (m).")
    commentaire: str = Field("", max_length=500)
    origine: Origine = Field(Origine.TERRAIN, description="`terrain` depuis la PWA ; `synthetique` pour les jeux de démo.")
    photo: PhotoMeta | None = Field(None, description="Absent si pas de photo ou si la détection a échoué.")

    @field_validator("cree_le")
    @classmethod
    def _fuseau_obligatoire(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("cree_le doit contenir un fuseau horaire (ex. suffixe Z)")
        return v


class Point(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["Point"]
    coordinates: tuple[float, float] = Field(..., description="[longitude, latitude] en WGS84 (ordre GeoJSON).")

    @field_validator("coordinates")
    @classmethod
    def _bornes(cls, v: tuple[float, float]) -> tuple[float, float]:
        lon, lat = v
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError("coordonnées hors bornes WGS84 (attendu [lon, lat])")
        return v


class SignalementFeature(BaseModel):
    """Un signalement = une Feature GeoJSON Point."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["Feature"]
    geometry: Point
    properties: ProprietesSignalement


class SignalementLot(BaseModel):
    type: Literal["FeatureCollection"]
    features: list[dict] = Field(..., max_length=500, description="Validées une par une : une erreur n'invalide pas le lot.")


# ----------------------------------------------------------------------------- réponses


class MotifDetail(BaseModel):
    code: Motif
    message: str


class ReponseSignalement(BaseModel):
    id: UUID
    statut: StatutSignalement
    recu_le: datetime
    motifs: list[MotifDetail] = []
    photo_attendue: bool = Field(..., description="Vrai si `photo` est déclarée mais pas encore reçue.")
    deja_recu: bool = Field(False, description="Vrai si ce même signalement avait déjà été reçu (renvoi).")


class ErreurChamp(BaseModel):
    champ: str
    message: str


class ReponseErreur(BaseModel):
    code: Motif
    message: str
    erreurs: list[ErreurChamp] = []


class ResultatLot(BaseModel):
    index: int
    id: UUID | None
    http: int
    resultat: ReponseSignalement | ReponseErreur


class ReponseLot(BaseModel):
    resultats: list[ResultatLot]


class ConfigTerrain(BaseModel):
    """Ce que la PWA met en cache au démarrage pour fonctionner hors connexion."""

    schema_version: int
    version_parametres: int
    bbox: tuple[float, float, float, float]
    types_autorises: list[TypeDepot]
    volumes: dict[Volume, float]
    precision_gps_max_m: float
    photo_octets_max: int
    photo_cote_max_px: int
