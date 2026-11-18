"""API FastAPI. Contrat PWA : docs/CONTRAT_PWA_API.md. Documentation interactive : /docs.

    uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import __version__, db
from app.ingest import decisions as dec
from app.ingest.schema import SCHEMA_VERSION, ConfigTerrain, Motif, ReponseErreur
from app.ingest.service import PHOTO_COTE_MAX_PX, PHOTO_OCTETS_MAX, Ingesteur
from app.params import docs as pdocs
from app.params.loader import ErreurParametres, charger, dict_effectif, lister_scenarios
from app.params.models import Parametres
from app.plan import calcul as plan_calcul

LOT_MAX = 500


class DemandePlan(BaseModel):
    scenario: str | None = None
    surcharges: dict[str, Any] | None = None


class DemandeArbitrage(BaseModel):
    plan_id: int | None = Field(None, description="Plan à arbitrer (défaut : le dernier calculé).")
    jours: int = Field(20, ge=5, le=90, description="Horizon de simulation de chaque évaluation.")


class InterventionSimulation(BaseModel):
    jour: int = Field(ge=1, le=365)
    camions_location: int = Field(0, ge=0, le=50)
    renfort_laabal: float = Field(0, ge=0, le=1)
    subvention_fcfa: float = Field(0, ge=0)


class DemandeSimulation(BaseModel):
    plan_id: int | None = Field(None, description="Plan simulé (défaut : le dernier calculé).")
    scenario: str | None = Field(None, description="Paramètres simulés (défaut : ceux du scénario du plan).")
    surcharges: dict[str, Any] | None = None
    jours: int | None = Field(None, ge=1, le=365)
    repetitions: int | None = Field(None, ge=1, le=20)
    intervention: InterventionSimulation | None = None


def _json(code: int, modele: Any) -> JSONResponse:
    contenu = modele.model_dump(mode="json") if hasattr(modele, "model_dump") else modele
    return JSONResponse(status_code=code, content=contenu)


def _erreur_json_invalide(message: str) -> JSONResponse:
    return _json(422, ReponseErreur(code=Motif.CHAMP_INVALIDE, message=message))


def create_app(
    chemin_db: Path | str | None = None,
    params: Parametres | None = None,
    maintenant: Callable[[], datetime] | None = None,
    dossier_photos: Path | None = None,
    reseau=None,
) -> FastAPI:
    params = params or charger()
    cx: sqlite3.Connection = db.connecter(chemin_db)
    kw = {"maintenant": maintenant} if maintenant else {}
    ing = Ingesteur(cx, params, dossier_photos=dossier_photos, **kw)

    app = FastAPI(title="Assainissement de Ouaga — API", version=__version__,
                  description="Contrat PWA : docs/CONTRAT_PWA_API.md")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "https://localhost:5173", "http://localhost:5174",
                       "https://localhost:5174"],
        allow_methods=["*"], allow_headers=["*"],
    )
    app.state.cx, app.state.ingesteur, app.state.params = cx, ing, params
    app.state.reseau = reseau  # None → réseau OSM réel chargé à la demande

    # ------------------------------------------------------------------ santé / config terrain

    @app.get("/api/sante")
    def sante() -> dict:
        return {"ok": True, "version": __version__}

    @app.get("/api/terrain/config", response_model=ConfigTerrain)
    def config_terrain() -> ConfigTerrain:
        s = params.signalements
        return ConfigTerrain(
            schema_version=SCHEMA_VERSION, version_parametres=params.meta.version, bbox=params.zone.bbox,
            types_autorises=s.types_autorises, volumes=s.volume_m3, precision_gps_max_m=s.precision_gps_max_m,
            photo_octets_max=PHOTO_OCTETS_MAX, photo_cote_max_px=PHOTO_COTE_MAX_PX,
        )

    # ------------------------------------------------------------------ signalements (contrat §4)

    @app.post("/api/signalements")
    async def poster_signalement(request: Request) -> JSONResponse:
        try:
            brut = json.loads(await request.body())
        except (json.JSONDecodeError, UnicodeDecodeError):
            return _erreur_json_invalide("Corps JSON illisible")
        code, rep = ing.recevoir(brut, canal="pwa")
        return _json(code, rep)

    @app.post("/api/signalements/lot")
    async def poster_lot(request: Request) -> JSONResponse:
        try:
            brut = json.loads(await request.body())
        except (json.JSONDecodeError, UnicodeDecodeError):
            return _erreur_json_invalide("Corps JSON illisible")
        if not isinstance(brut, dict) or brut.get("type") != "FeatureCollection" or not isinstance(
            brut.get("features"), list
        ):
            return _erreur_json_invalide("Attendu une FeatureCollection")
        if len(brut["features"]) > LOT_MAX:
            return _erreur_json_invalide(f"Lot limité à {LOT_MAX} éléments")
        return JSONResponse({"resultats": _traiter_lot(brut["features"], "lot", None)})

    def _traiter_lot(features: list, canal: str, source: str | None) -> list[dict]:
        out = []
        for i, f in enumerate(features):
            code, rep = ing.recevoir(f, canal=canal, source=source, index=i)
            id_ = getattr(rep, "id", None)
            if id_ is None and isinstance(f, dict):
                id_ = (f.get("properties") or {}).get("id") if isinstance(f.get("properties"), dict) else None
            out.append({"index": i, "id": str(id_) if id_ else None, "http": code,
                        "resultat": rep.model_dump(mode="json")})
        return out

    @app.put("/api/signalements/{id_}/photo", status_code=204)
    async def poster_photo(id_: str, request: Request) -> Response:
        octets = await request.body()
        code, message = ing.recevoir_photo(id_, octets, request.headers.get("content-type"))
        if code == 204:
            return Response(status_code=204)
        return JSONResponse(status_code=code, content={"message": message})

    @app.get("/api/signalements/{id_}")
    def statut_signalement(id_: str) -> JSONResponse:
        rep = ing.statut(id_)
        if not rep:
            raise HTTPException(404, "Signalement inconnu")
        return _json(200, rep)

    @app.get("/api/signalements")
    def statuts_appareil(appareil: str = Query(..., description="UUID de l'appareil")) -> list[dict]:
        return [r.model_dump(mode="json") for r in ing.statuts_appareil(appareil)]

    # ------------------------------------------------------------------ Laabal

    @app.get("/api/laabal/file")
    def file_laabal(limite: int = 200) -> list[dict]:
        lignes = cx.execute(
            """SELECT id, lon, lat, cree_le, type_depot, volume, volume_m3, origine, motifs_json, score_priorite,
               photo_recue FROM signalements WHERE statut = 'a_verifier'
               ORDER BY score_priorite DESC, cree_le LIMIT ?""", (limite,)
        ).fetchall()
        return [{**dict(r), "motifs": json.loads(r["motifs_json"])} for r in lignes]

    @app.post("/api/signalements/{id_}/decision")
    def decider(id_: str, decision: dec.Decision) -> dict:
        try:
            return dec.decider(cx, id_, decision)
        except dec.ErreurDecision as e:
            raise HTTPException(e.http, str(e)) from e

    @app.get("/api/signalements/{id_}/historique")
    def historique(id_: str) -> list[dict]:
        return dec.historique(cx, id_)

    # ------------------------------------------------------------------ tableau de bord

    @app.get("/api/carte/signalements")
    def carte_signalements(statut: list[str] | None = Query(None)) -> dict:
        sql = "SELECT * FROM signalements"
        args: list[Any] = []
        if statut:
            sql += f" WHERE statut IN ({','.join('?' * len(statut))})"
            args = statut
        features = []
        for r in cx.execute(sql, args):
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
                "properties": {
                    "id": r["id"], "statut": r["statut"], "origine": r["origine"], "type_depot": r["type_depot"],
                    "volume": r["volume"], "volume_m3": r["volume_m3"], "cree_le": r["cree_le"],
                    "motifs": json.loads(r["motifs_json"]), "score_priorite": r["score_priorite"],
                    "fusionne_dans": r["fusionne_dans"], "photo": bool(r["photo_recue"]),
                },
            })
        return {"type": "FeatureCollection", "features": features}

    @app.post("/api/import")
    async def importer(request: Request, source: str = Query("import.geojson")) -> dict:
        """Import GeoJSON (même circuit que la PWA). Ne plante jamais : renvoie un rapport."""
        try:
            brut = json.loads(await request.body())
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            ing._journal(ing.maintenant(), "import_geojson", source, None, Motif.CHAMP_INVALIDE,
                         f"Fichier illisible : {e}", None)
            return {"source": source, "lisible": False, "message": f"Fichier illisible : {e}", "resultats": []}
        if isinstance(brut, dict) and brut.get("type") == "FeatureCollection" and isinstance(brut.get("features"), list):
            features = brut["features"]
        elif isinstance(brut, dict) and brut.get("type") == "Feature":
            features = [brut]
        else:
            return {"source": source, "lisible": False, "message": "Attendu une Feature ou FeatureCollection",
                    "resultats": []}
        resultats = _traiter_lot(features, "import_geojson", source)
        bilan: dict[str, int] = {}
        for r in resultats:
            cle = r["resultat"].get("statut") or r["resultat"].get("code")
            bilan[cle] = bilan.get(cle, 0) + 1
        return {"source": source, "lisible": True, "total": len(features), "bilan": bilan, "resultats": resultats}

    @app.get("/api/rejets-techniques")
    def rejets_techniques(limite: int = 100) -> list[dict]:
        return [dict(r) for r in cx.execute("SELECT * FROM rejets_techniques ORDER BY id DESC LIMIT ?", (limite,))]

    # ------------------------------------------------------------------ plan de gestion

    verrou_plan = Lock()

    @app.post("/api/plan/calculer")
    def calculer_plan(demande: DemandePlan) -> dict:
        """Recalcule le plan (placement + tournées) pour un scénario. Bloquant, < 30 s visé."""
        try:
            p = charger(demande.scenario, demande.surcharges)
        except ErreurParametres as e:
            raise HTTPException(422, str(e)) from e
        if not verrou_plan.acquire(blocking=False):
            raise HTTPException(409, "Un recalcul est déjà en cours")
        try:
            precedent = plan_calcul.dernier(cx)
            plan = plan_calcul.calculer(p, demande.scenario, cx, precedent=precedent, reseau_=_reseau_app())
        except FileNotFoundError as e:
            raise HTTPException(503, f"Réseau routier absent : {e}") from e
        finally:
            verrou_plan.release()
        plan["surcharges"] = demande.surcharges  # pour relire le plan avec SES paramètres (diagnostic, simulation)
        plan["difference"] = plan_calcul.resume_diff(precedent, plan)
        plan["id"] = plan_calcul.enregistrer(cx, plan)
        return plan

    def _reseau_app():
        return app.state.reseau if getattr(app.state, "reseau", None) is not None else plan_calcul.reseau()

    @app.get("/api/plan/dernier")
    def plan_dernier() -> dict:
        plan = plan_calcul.dernier(cx)
        if not plan:
            raise HTTPException(404, "Aucun plan calculé")
        return plan

    @app.get("/api/plans")
    def plans() -> list[dict]:
        out = []
        for r in cx.execute("SELECT id, scenario, calcule_le, plan_json FROM plans ORDER BY id DESC LIMIT 50"):
            pl = json.loads(r["plan_json"])
            out.append({"id": r["id"], "scenario": r["scenario"], "calcule_le": r["calcule_le"],
                        "duree_s": pl.get("duree_s"), "indicateurs": pl.get("indicateurs"),
                        "controles_ok": sum(c["ok"] for c in pl.get("controles", [])),
                        "controles": len(pl.get("controles", []))})
        return out

    @app.get("/api/plans/{id_}")
    def plan_par_id(id_: int) -> dict:
        r = cx.execute("SELECT id, plan_json FROM plans WHERE id = ?", (id_,)).fetchone()
        if not r:
            raise HTTPException(404, "Plan inconnu")
        return {"id": r["id"], **json.loads(r["plan_json"])}

    # ------------------------------------------------------------------ simulation

    @app.post("/api/simulation")
    def simuler(demande: DemandeSimulation) -> dict:
        """Simule un plan sur N jours (multi-acteurs, graine fixe). Permet le « et si » : un plan calculé
        pour un scénario peut être simulé avec les paramètres d'un autre."""
        from app.sim.executer import simuler as lancer

        if demande.plan_id is not None:
            r = cx.execute("SELECT id, plan_json FROM plans WHERE id = ?", (demande.plan_id,)).fetchone()
            plan = {"id": r["id"], **json.loads(r["plan_json"])} if r else None
        else:
            plan = plan_calcul.dernier(cx)
        if not plan:
            raise HTTPException(404, "Aucun plan à simuler : calculer d'abord un plan")
        scenario = demande.scenario or (plan.get("scenario") if plan.get("scenario") in lister_scenarios() else None)
        surcharges = demande.surcharges if demande.surcharges is not None else (
            plan.get("surcharges") if not demande.scenario or demande.scenario == plan.get("scenario") else None)
        try:
            p = charger(scenario, surcharges)
        except ErreurParametres as e:
            raise HTTPException(422, str(e)) from e
        from app.sim.modele import Leviers

        action = demande.intervention
        if action and action.jour > (demande.jours or p.simulation.duree_jours):
            raise HTTPException(422, "La date de l’intervention dépasse l’horizon simulé.")
        if action and action.subvention_fcfa > p.abonnement.prix_mensuel_fcfa:
            raise HTTPException(422, "L’aide mensuelle dépasse le prix de l’abonnement.")
        resultat = lancer(p, plan, demande.jours, demande.repetitions,
                          leviers=Leviers(**action.model_dump(exclude={"jour"})) if action else None,
                          jour_intervention=action.jour if action else 1)
        resultat["intervention"] = action.model_dump() if action else None
        resultat["scenario_parametres"] = scenario or "reference"
        return resultat

    # ------------------------------------------------------------------ IA (8.5) : diagnostic et arbitrage de crise

    def _plan_et_params(plan_id: int | None):
        if plan_id is not None:
            r = cx.execute("SELECT id, plan_json FROM plans WHERE id = ?", (plan_id,)).fetchone()
            plan = {"id": r["id"], **json.loads(r["plan_json"])} if r else None
        else:
            plan = plan_calcul.dernier(cx)
        if not plan:
            raise HTTPException(404, "Aucun plan : calculer d'abord un plan")
        scenario = plan.get("scenario") if plan.get("scenario") in lister_scenarios() else None
        return plan, charger(scenario, plan.get("surcharges"))

    @app.get("/api/ia/diagnostic")
    def diagnostic(plan_id: int | None = None) -> dict:
        """Analyse déterministe des causes de tension d'un plan (aucun modèle de langage)."""
        from app.ai.diagnostic import diagnostiquer

        plan, p = _plan_et_params(plan_id)
        return diagnostiquer(plan, p, _reseau_app())

    @app.post("/api/ia/arbitrage")
    def arbitrage(demande: DemandeArbitrage) -> dict:
        """Front de Pareto (NSGA-II) des leviers de crise, évalués sur la simulation multi-acteurs."""
        from app.ai.arbitrage import arbitrer
        from app.geo.zone import arrondissements as arr

        plan, p = _plan_et_params(demande.plan_id)
        if not p.ia.active or not p.ia.arbitrage_crise:
            raise HTTPException(409, "Arbitrage IA désactivé dans les paramètres (ia.arbitrage_crise)")
        return arbitrer(p, plan, arr(p), jours=demande.jours)

    # ------------------------------------------------------------------ réseau : tronçons (événements en direct)

    @app.get("/api/reseau/troncon")
    def troncon_proche(lon: float, lat: float) -> dict:
        """Voie OSM la plus proche d'un clic sur la carte (pour la fermer en direct)."""
        t = _reseau_app().troncon_proche(lon, lat)
        if t is None:
            raise HTTPException(404, "Aucune voie à moins de 150 m de ce point")
        return t

    @app.get("/api/reseau/troncons")
    def troncons(ids: str = Query(..., description="Identifiants de voies OSM séparés par des virgules")) -> dict:
        r = _reseau_app()
        features = []
        for brut in ids.split(","):
            if brut.strip().lstrip("-").isdigit():
                t = r.troncon(int(brut))
                if t["geometrie"]["coordinates"]:
                    features.append({"type": "Feature", "geometry": t.pop("geometrie"), "properties": t})
        return {"type": "FeatureCollection", "features": features}

    # ------------------------------------------------------------------ pont PWA terrain (pwa/backend) ↔ plateforme

    from app.ingest import pont_pwa

    @app.post("/api/pont-pwa/synchroniser")
    def synchroniser_pwa() -> dict:
        """Aller : rapports de la PWA → circuit d'ingestion. Retour : statuts Laabal → PWA."""
        return pont_pwa.synchroniser(cx, ing)

    @app.get("/api/pont-pwa/etat")
    def etat_pont_pwa() -> dict:
        return pont_pwa.etat(cx)

    intervalle = float(os.environ.get("OUAGA_PONT_PWA_AUTO", "0") or 0)
    if intervalle > 0:  # synchronisation automatique en arrière-plan (démo intégrée)
        import threading
        import time as _time

        def boucle() -> None:
            while True:
                try:
                    pont_pwa.synchroniser(cx, ing)
                except Exception:
                    import logging

                    logging.getLogger("pont_pwa").exception("Synchronisation PWA en échec")
                _time.sleep(intervalle)

        threading.Thread(target=boucle, name="pont-pwa", daemon=True).start()

    # ------------------------------------------------------------------ exports de données ouvertes (tâche Codex n°1)

    from app.api import exports
    from app.api import prediction as routes_prediction

    app.include_router(exports.router)
    app.include_router(routes_prediction.router)  # IA 8.1 (tâche Codex n°2)

    # ------------------------------------------------------------------ paramètres / zone

    @app.get("/api/scenarios")
    def scenarios() -> list[str]:
        return lister_scenarios()

    @app.get("/api/parametres")
    def parametres(scenario: str | None = None) -> dict:
        try:
            return charger(scenario).model_dump(mode="json")
        except ErreurParametres as e:
            raise HTTPException(422, str(e)) from e

    @app.get("/api/parametres/brut")
    def parametres_bruts(scenario: str | None = None) -> dict:
        return dict_effectif(scenario)

    @app.get("/api/parametres/inventaire")
    def inventaire(scenario: str | None = None) -> list[dict]:
        return pdocs.inventaire(charger(scenario))

    @app.get("/api/parametres/schema")
    def schema_parametres() -> dict:
        return Parametres.model_json_schema()

    @app.get("/api/zone/arrondissements")
    def arrondissements() -> dict:
        from app.geo.zone import arrondissements as arr

        return arr(params)

    return app


app = create_app()
