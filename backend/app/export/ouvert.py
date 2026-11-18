"""Construction des documents publics à partir d'une liste fermée de champs."""
import sqlite3
from datetime import UTC, datetime
from xml.etree import ElementTree as ET

LICENCE = "ODbL-1.0"
# à valider sur le wiki OSM et avec la communauté OSM du Burkina avant tout versement
# Pistes à examiner : landuse=landfill (décharge), amenity=waste_disposal (point de dépôt).
# Aucun de ces usages ne décrit nécessairement un dépotoir sauvage.
TAGS_OSM = {
    "fixme": "à vérifier sur le terrain avant versement",
    "source": "survey",
    "note": "Dépôt {type_depot}, volume estimé : {volume} ({volume_m3} m³). Confirmation : {confirme_le}.",
    "CLE_PRINCIPALE_A_VALIDER": None,  # Marqueur interne, omis du XML.
}


def collection(cx: sqlite3.Connection, *, synthetique: bool = False, licence: str = LICENCE) -> dict:
    origine = "synthetique" if synthetique else "terrain"
    lignes = cx.execute("""
        SELECT s.id, lon, lat, date(cree_le) AS date, type_depot, volume, volume_m3, statut, origine,
               (SELECT date(decide_le) FROM decisions WHERE signalement_id = s.id AND decision = 'confirmer'
                ORDER BY id DESC LIMIT 1) AS confirme_le,
               (SELECT COUNT(DISTINCT signalement_id) FROM decisions
                WHERE cible_id = s.id AND decision = 'fusionner') AS signalements_rattaches
        FROM signalements s WHERE origine = ? AND (? OR statut = 'confirme') ORDER BY s.id
    """, (origine, synthetique))
    elements = []
    for ligne in lignes:
        champs = dict(ligne)
        point = [round(champs.pop(axe), 5) for axe in ("lon", "lat")]
        elements.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": point},
                         "properties": champs})
    return {"type": "FeatureCollection", "metadata": {
        "titre": "Signalements synthétiques" if synthetique else "Signalements de terrain vérifiés",
        "licence": licence, "licence_statut": "à confirmer", "attribution": "Projet Assainissement de Ouaga",
        "genere_le": datetime.now(UTC).isoformat(), "nombre": len(elements), "origine": origine,
        "avertissement": ("Données fictives de démonstration." if synthetique else
                          "Observations vérifiées par la brigade Laabal à la date indiquée. La situation évolue."),
    }, "features": elements}


def document_osm(verifies: dict) -> bytes:
    racine = ET.Element("osm", version="0.6", generator="Assainissement de Ouaga", upload="never")
    for index, element in enumerate(verifies["features"], 1):
        p = element["properties"]
        if (p["origine"], p["statut"]) != ("terrain", "confirme"):
            raise ValueError("Le brouillon OSM exige une observation de terrain confirmée")
        lon, lat = element["geometry"]["coordinates"]
        noeud = ET.SubElement(racine, "node", id=str(-index), lon=str(lon), lat=str(lat))
        libelles = {**p, "type_depot": {"menager": "ménager", "vegetaux": "végétaux"}.get(p["type_depot"], p["type_depot"]),
                    "confirme_le": p["confirme_le"] or "date inconnue"}
        for cle, modele in TAGS_OSM.items():
            if modele is not None:
                ET.SubElement(noeud, "tag", k=cle, v=modele.format_map(libelles))
    ET.indent(racine)
    return ET.tostring(racine, encoding="utf-8", xml_declaration=True)
