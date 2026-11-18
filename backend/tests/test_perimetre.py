import json
from contextlib import closing

import pytest
from shapely.geometry import Polygon

from app import config, db
from app.ingest.service import Ingesteur
from tests.conftest import MAINTENANT


@pytest.mark.parametrize("point,statut", [
    ((-1.51, 12.39), "rejete"), ((-1.55, 12.36), "a_verifier"), ((-1.56, 12.35), "a_verifier"),
])
def test_contour(params, point, statut):
    triangle = Polygon([(-1.56, 12.35), (-1.50, 12.35), (-1.56, 12.40)])
    exemple = config.ROOT / "docs/contrat/exemples/signalement_sans_photo.json"
    observation = json.loads(exemple.read_text(encoding="utf-8"))
    observation["geometry"]["coordinates"] = point
    with closing(db.connecter(":memory:")) as cx:
        service = Ingesteur(cx, params, maintenant=lambda: MAINTENANT, perimetre=triangle)
        code, reponse = service.recevoir(observation)
    assert code == 201 and reponse.statut == statut
    if statut == "rejete":
        assert any(m.code == "HORS_PERIMETRE" and "contour" in m.message for m in reponse.motifs)
