"""Données SYNTHÉTIQUES (étiquetées `origine = synthetique`) et jeu de PIÈGES.

Tout est déterministe pour une graine et une date de référence données.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np

from app.domain import Origine, TypeDepot, Volume
from app.params.models import Parametres

CENTRE_OUAGA = (-1.5197, 12.3714)  # centre-ville approximatif


def _uuid(rng: np.random.Generator) -> str:
    return str(uuid.UUID(bytes=rng.bytes(16), version=4))


def _feature(lon: float, lat: float, **props: Any) -> dict[str, Any]:
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
            "properties": props}


def _props(id_: str, appareil: str, quand: datetime, **autres: Any) -> dict[str, Any]:
    base = {
        "schema_version": 1,
        "id": id_,
        "cree_le": quand.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "appareil": appareil,
        "type_depot": TypeDepot.MENAGER.value,
        "volume": Volume.BROUETTE.value,
        "precision_m": 10.0,
        "origine": Origine.SYNTHETIQUE.value,
    }
    base.update(autres)
    return base


# --------------------------------------------------------------------------- jeu synthétique


def signalements_synthetiques(
    params: Parametres, n: int = 400, maintenant: datetime | None = None, nb_foyers: int = 30
) -> dict[str, Any]:
    """Signalements fictifs groupés autour de « foyers » (marchés, caniveaux…), sur 30 jours."""
    maintenant = maintenant or datetime.now(UTC)
    rng = np.random.default_rng(params.meta.graine)
    o, s, e, n_ = params.zone.bbox
    m_lon, m_lat = 1 / 108_600, 1 / 110_600  # degrés par mètre à 12° N

    foyers = []
    while len(foyers) < nb_foyers:
        lon = rng.normal(CENTRE_OUAGA[0], 0.045)
        lat = rng.normal(CENTRE_OUAGA[1], 0.040)
        if o < lon < e and s < lat < n_:
            foyers.append((lon, lat, _uuid(rng)))  # un appareil (équipe) par foyer

    types = [t.value for t in TypeDepot]
    p_types = [0.40, 0.20, 0.10, 0.08, 0.17, 0.05]
    volumes = [v.value for v in Volume]
    p_vol = [0.35, 0.35, 0.22, 0.08]

    features = []
    for _ in range(n):
        lon0, lat0, appareil = foyers[rng.integers(len(foyers))]
        lon = float(np.clip(lon0 + rng.normal(0, 250) * m_lon, o, e))
        lat = float(np.clip(lat0 + rng.normal(0, 250) * m_lat, s, n_))
        quand = maintenant - timedelta(minutes=float(rng.uniform(60, 30 * 24 * 60)))
        features.append(
            _feature(lon, lat, **_props(
                _uuid(rng), appareil, quand,
                type_depot=str(rng.choice(types, p=p_types)),
                volume=str(rng.choice(volumes, p=p_vol)),
                precision_m=float(round(rng.gamma(2.0, 6.0) + 3, 1)),
                equipe="Synthétique",
            ))
        )
    features.sort(key=lambda f: f["properties"]["cree_le"])
    return {
        "type": "FeatureCollection",
        "metadata": {
            "origine": Origine.SYNTHETIQUE.value,
            "avertissement": "Données FICTIVES générées pour la démonstration. Ne décrivent pas la réalité.",
            "graine": params.meta.graine,
            "genere_le": maintenant.isoformat(),
        },
        "features": features,
    }


# --------------------------------------------------------------------------- pièges


def pieges(params: Parametres, maintenant: datetime | None = None) -> list[dict[str, Any]]:
    """Liste ORDONNÉE de cas piégés : {nom, feature, attendu}.

    `attendu` : {"http": int, "statut"?: str, "motif"?: str}. L'ordre compte (doublons,
    conflits et vitesse dépendent des envois précédents).
    """
    maintenant = maintenant or datetime.now(UTC)
    rng = np.random.default_rng(1234)
    h = lambda **kw: maintenant + timedelta(**kw)
    D = {k: _uuid(rng) for k in ("ref", "doublon", "vitesse", "inondation", "gps", "divers")}
    P0 = CENTRE_OUAGA
    cas: list[dict[str, Any]] = []

    def ajout(nom: str, feature: Any, http: int, statut: str | None = None, motif: str | None = None) -> None:
        attendu: dict[str, Any] = {"http": http}
        if statut:
            attendu["statut"] = statut
        if motif:
            attendu["motif"] = motif
        cas.append({"nom": nom, "feature": feature, "attendu": attendu})

    id_ref = _uuid(rng)
    ref = _feature(*P0, **_props(id_ref, D["ref"], h(hours=-2), origine="terrain"))
    ajout("valide_reference", ref, 201, "a_verifier")
    ajout("renvoi_identique", ref, 200, "a_verifier")
    conflit = _feature(*P0, **_props(id_ref, D["ref"], h(hours=-2), origine="terrain", volume="camion"))
    ajout("conflit_meme_id_contenu_different", conflit, 409, motif="CONFLIT_ID")

    ajout("doublon_a_10m", _feature(P0[0] + 0.00009, P0[1], **_props(_uuid(rng), D["doublon"], h(hours=-1))),
          201, "a_verifier", "DOUBLON_PROBABLE")
    ajout("hors_perimetre_bobo_dioulasso", _feature(-4.2979, 11.1771, **_props(_uuid(rng), D["divers"], h(hours=-1))),
          201, "rejete", "HORS_PERIMETRE")
    ajout("latitude_longitude_inversees", _feature(P0[1], P0[0], **_props(_uuid(rng), D["divers"], h(hours=-1))),
          201, "rejete", "HORS_PERIMETRE")
    ajout("date_future", _feature(-1.505, 12.360, **_props(_uuid(rng), D["divers"], h(days=2))),
          201, "rejete", "DATE_FUTURE")
    ajout("trop_ancien", _feature(-1.506, 12.361, **_props(_uuid(rng), D["divers"], h(days=-400))),
          201, "rejete", "TROP_ANCIEN")
    ajout("gps_imprecis", _feature(-1.500, 12.390, **_props(_uuid(rng), D["gps"], h(hours=-3), precision_m=800)),
          201, "a_verifier", "GPS_IMPRECIS")

    # Vitesse impossible : ~15 km en 5 minutes avec le même appareil.
    ajout("vitesse_depart", _feature(-1.600, 12.300, **_props(_uuid(rng), D["vitesse"], h(minutes=-30))),
          201, "a_verifier")
    ajout("vitesse_impossible", _feature(-1.460, 12.300, **_props(_uuid(rng), D["vitesse"], h(minutes=-25))),
          201, "a_verifier", "VITESSE_IMPOSSIBLE")

    # Inondation : 22 signalements en ~30 min par le même appareil (points espacés de 200 m).
    seuil = params.signalements.max_par_appareil_heure
    nb = seuil + 2
    for i in range(nb):
        f = _feature(-1.600 + i * 0.00185, 12.440,
                     **_props(_uuid(rng), D["inondation"], h(minutes=-60 + i * 80 / 60)))
        if i == nb - 1:
            ajout("inondation_appareil", f, 201, "a_verifier", "INONDATION_APPAREIL")
        else:
            ajout(f"inondation_{i:02d}", f, 201)

    # Rejets techniques (422) : rien n'est enregistré, tout est journalisé.
    sans_volume = _props(_uuid(rng), D["divers"], h(hours=-1))
    sans_volume.pop("volume")
    ajout("champ_manquant", _feature(-1.51, 12.36, **sans_volume), 422, motif="CHAMP_INVALIDE")
    ajout("volume_inconnu", _feature(-1.51, 12.36, **_props(_uuid(rng), D["divers"], h(hours=-1), volume="benne")),
          422, motif="CHAMP_INVALIDE")
    poly = {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[-1.51, 12.36], [-1.50, 12.36],
            [-1.50, 12.37], [-1.51, 12.36]]]}, "properties": _props(_uuid(rng), D["divers"], h(hours=-1))}
    ajout("geometrie_polygone", poly, 422, motif="GEOMETRIE_INVALIDE")
    sans_fuseau = _props(_uuid(rng), D["divers"], h(hours=-1))
    sans_fuseau["cree_le"] = sans_fuseau["cree_le"].replace("Z", "")
    ajout("date_sans_fuseau", _feature(-1.51, 12.36, **sans_fuseau), 422, motif="CHAMP_INVALIDE")
    ajout("champ_inconnu", _feature(-1.51, 12.36, **_props(_uuid(rng), D["divers"], h(hours=-1), gravite=5)),
          422, motif="CHAMP_INVALIDE")
    ajout("version_schema_2", _feature(-1.51, 12.36, **_props(_uuid(rng), D["divers"], h(hours=-1), schema_version=2)),
          422, motif="VERSION_SCHEMA")
    ajout("pas_un_objet", "n'importe quoi", 422, motif="CHAMP_INVALIDE")
    return cas
