import json
import threading

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from app.export import jeu
from app.export.ouvert import collection, document_osm

router = APIRouter(prefix="/api/export")
_CACHE: dict = {}
_VERROU = threading.Lock()


@router.get("/signalements_verifies.geojson")
def verifies(request: Request):
    return JSONResponse(collection(request.app.state.cx), media_type="application/geo+json")


@router.get("/signalements_synthetiques.geojson")
def synthetiques(request: Request):
    return JSONResponse(collection(request.app.state.cx, synthetique=True), media_type="application/geo+json")


@router.get("/osm_a_examiner.osm")
def osm(request: Request):
    return Response(document_osm(collection(request.app.state.cx)), media_type="application/xml",
                    headers={"Content-Disposition": 'attachment; filename="export_osm_a_examiner.osm"'})


def _jeu_complet(request: Request, plan_id: int | None):
    """Jeu construit depuis le plan de référence (ou `plan_id`) ; mis en cache tant que le plan et les
    signalements n'ont pas changé."""
    cx = request.app.state.cx
    plan = jeu.plan_de_reference(cx, plan_id)
    if plan is None:
        raise HTTPException(404, "Aucun plan calculé : lancer d'abord un calcul de plan.")
    etat = cx.execute("SELECT COUNT(*), MAX(recu_le) FROM signalements").fetchone()
    decis = cx.execute("SELECT MAX(id) FROM decisions").fetchone()
    cle = (plan["id"], tuple(etat), tuple(decis))
    with _VERROU:
        if _CACHE.get("cle") != cle:
            reseau = getattr(request.app.state, "reseau", None)
            if reseau is None:
                from app.plan import calcul

                reseau = calcul.reseau()
            jeux, paquet, texte, osm_, erreurs = jeu.produire(cx, plan, reseau)
            _CACHE.update(cle=cle, jeux=jeux, paquet=paquet, texte=texte, osm=osm_, erreurs=erreurs)
        return _CACHE


@router.get("/jeu_ouvert.zip")
def jeu_ouvert(request: Request, plan_id: int | None = None):
    c = _jeu_complet(request, plan_id)
    if c["erreurs"]:
        raise HTTPException(500, {"message": "Jeu non conforme", "erreurs": c["erreurs"][:20]})
    return Response(jeu.zip_jeu(c["jeux"], c["paquet"], c["texte"], c["osm"]), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="assainissement_ouaga_jeu_ouvert.zip"'})


@router.get("/datapackage.json")
def paquet(request: Request, plan_id: int | None = None):
    return JSONResponse(_jeu_complet(request, plan_id)["paquet"])


@router.get("/inventaire")
def inventaire(request: Request, plan_id: int | None = None):
    c = _jeu_complet(request, plan_id)
    return {"fichiers": [{"nom": n, "titre": jeu.FICHIERS[n]["titre"], "elements": len(fc["features"]),
                          "origine": fc["metadata"]["origine"]} for n, fc in c["jeux"].items()],
            "valide": not c["erreurs"], "erreurs": c["erreurs"][:20]}


@router.get("/{nom}.geojson")
def fichier(nom: str, request: Request, plan_id: int | None = None):
    nom = f"{nom}.geojson"
    if nom not in jeu.FICHIERS:
        raise HTTPException(404, "Fichier inconnu")
    fc = _jeu_complet(request, plan_id)["jeux"][nom]
    return Response(json.dumps(fc, ensure_ascii=False), media_type="application/geo+json",
                    headers={"Content-Disposition": f'attachment; filename="{nom}"'})
