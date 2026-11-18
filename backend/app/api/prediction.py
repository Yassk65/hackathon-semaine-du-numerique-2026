import numpy as np
from fastapi import APIRouter, HTTPException, Request

from app.ai import prediction
from app.params.loader import ErreurParametres, charger

router = APIRouter(prefix="/api/ia/prediction")


@router.post("/entrainer")
def entrainer(request: Request):
    return prediction.entrainer(charger(), request.app.state.cx)


@router.get("/mailles")
def mailles(request: Request, scenario: str | None = None):
    try:
        params = charger(scenario)
    except ErreurParametres as exc:
        raise HTTPException(422, str(exc)) from exc
    r, d = prediction.contexte(params, None)
    resultat, modele = prediction._inference(params, d, request.app.state.cx, r, None, True)
    indices = np.flatnonzero(resultat["proba"] >= 0.05)
    meta = {k: resultat[k] for k in ("origine", "donnees_entrainement", "methode", "avertissement")}
    features = []
    for exp in prediction.contributions(resultat, modele, indices):
        i = exp["indice"]
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [float(d.lon[i]), float(d.lat[i])]},
                "properties": {
                    **meta,
                    **exp,
                    "proba": float(resultat["proba"][i]),
                    "volume_m3_j": float(resultat["volume_m3_j"][i]),
                },
            }
        )
    return {"type": "FeatureCollection", "metadata": meta, "features": features}
