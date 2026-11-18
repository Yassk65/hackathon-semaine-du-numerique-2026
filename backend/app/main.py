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
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app import __version__, db
from app.ai import import_intelligent
from app.ingest import decisions as dec
from app.ingest.schema import SCHEMA_VERSION, ConfigTerrain, Motif, ReponseErreur
from app.ingest.service import PHOTO_COTE_MAX_PX, PHOTO_OCTETS_MAX, Ingesteur
from app.params import docs as pdocs
from app.params.loader import ErreurParametres, charger, dict_effectif, lister_scenarios
from app.params.models import EvenementSim, Parametres
from app.plan import calcul as plan_calcul

LOT_MAX = 500


class DemandeReglages(BaseModel):
    """Réglages saisis par la mairie (flotte, coûts, budget) ; validés en entier avant écriture."""

    flotte: dict = Field(default_factory=dict)
    budget: dict = Field(default_factory=dict)
    confirmes: list[str] = Field(default_factory=list)
    motif: str = ""


class DemandeConnexion(BaseModel):
    identifiant: str = Field(..., min_length=1, max_length=40)
    mot_de_passe: str = Field(..., min_length=1, max_length=200)


class NouveauCompte(BaseModel):
    identifiant: str
    nom: str = ""
    role: str
    mot_de_passe: str


class ModifCompte(BaseModel):
    nom: str | None = None
    role: str | None = None
    actif: bool | None = None
    mot_de_passe: str | None = None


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
    evenements: list[EvenementSim] | None = Field(
        None, description="Événements datés ajoutés à ceux du scénario : pluies, panne, nouveau quartier, pic.")


class DemandeExportSimulation(DemandeSimulation):
    jour: int | None = Field(None, ge=1, le=365, description="Jour exporté (défaut : fin de l'horizon).")


class DemandeConsole(BaseModel):
    texte: str = Field(..., min_length=1, max_length=2000, description="Incident, météo ou consigne en texte libre.")
    plan_id: int | None = None
    jour: int = Field(1, ge=1, le=365, description="Jour d'application par défaut (si le texte n'en donne pas).")
    jours: int = Field(90, ge=1, le=365, description="Horizon de la simulation (les dates sont bornées).")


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
    auth: bool | None = None,
) -> FastAPI:
    params = params or charger()
    cx: sqlite3.Connection = db.connecter(chemin_db)
    kw = {"maintenant": maintenant} if maintenant else {}
    ing = Ingesteur(cx, params, dossier_photos=dossier_photos, **kw)

    app = FastAPI(title="Assainissement de Ouaga — API", version=__version__,
                  description="Contrat PWA : docs/CONTRAT_PWA_API.md")
    from fastapi.middleware.gzip import GZipMiddleware

    app.add_middleware(GZipMiddleware, minimum_size=2000)  # plans (≈ 1,5 Mo) et fond de carte (≈ 5 Mo) compressés
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "https://localhost:5173", "http://localhost:5174",
                       "https://localhost:5174"],
        allow_methods=["*"], allow_headers=["*"],
    )
    app.state.cx, app.state.ingesteur, app.state.params = cx, ing, params

    # ------------------------------------------------------------------ authentification et rôles
    from app import auth as authn

    authn.initialiser(cx)
    app.state.auth = (os.environ.get("OUAGA_AUTH", "1") != "0") if auth is None else auth

    @app.middleware("http")
    async def controle_acces(request: Request, call_next):
        chemin, methode = request.url.path, request.method
        if (not app.state.auth or methode == "OPTIONS" or not chemin.startswith("/api/")
                or authn.est_public(methode, chemin)):
            return await call_next(request)
        entete = request.headers.get("authorization", "")
        jeton = entete[7:].strip() if entete.lower().startswith("bearer ") else ""
        utilisateur = authn.utilisateur_du_jeton(cx, jeton) if jeton else None
        if not utilisateur:
            return JSONResponse(status_code=401, content={"detail": "Connexion requise"},
                                headers={"WWW-Authenticate": "Bearer"})
        autorises = authn.roles_autorises(methode, chemin)
        if utilisateur["role"] not in autorises:
            return JSONResponse(status_code=403, content={
                "detail": "Action réservée aux rôles : " + ", ".join(r for r in authn.ROLES if r in autorises)})
        request.state.utilisateur = utilisateur
        request.state.jeton = jeton
        return await call_next(request)

    @app.post("/api/auth/connexion")
    def connexion(demande: DemandeConnexion) -> dict:
        try:
            resultat = authn.connexion(cx, demande.identifiant.strip(), demande.mot_de_passe)
        except authn.Bloque as e:
            raise HTTPException(429, str(e)) from e
        if not resultat:
            raise HTTPException(401, "Identifiant ou mot de passe incorrect")
        jeton, utilisateur, expire = resultat
        return {"jeton": jeton, "utilisateur": utilisateur, "expire_le": expire}

    @app.get("/api/auth/moi")
    def moi(request: Request) -> dict:
        if not app.state.auth:
            return {"identifiant": "dev", "nom": "Mode développement (sans authentification)", "role": "admin",
                    "actif": True, "auth": False}
        return {**request.state.utilisateur, "auth": True}

    @app.post("/api/auth/deconnexion", status_code=204)
    def deconnexion(request: Request) -> Response:
        if app.state.auth:
            authn.deconnexion(cx, request.state.jeton)
        return Response(status_code=204)

    @app.get("/api/utilisateurs")
    def comptes() -> list[dict]:
        return authn.lister(cx)

    @app.post("/api/utilisateurs", status_code=201)
    def creer_compte(compte: NouveauCompte) -> dict:
        try:
            return authn.creer(cx, compte.identifiant, compte.nom, compte.role, compte.mot_de_passe)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    @app.patch("/api/utilisateurs/{uid}")
    def modifier_compte(uid: int, modif: ModifCompte) -> dict:
        try:
            return authn.modifier(cx, uid, role=modif.role, actif=modif.actif, mot_de_passe=modif.mot_de_passe,
                                  nom=modif.nom)
        except LookupError as e:
            raise HTTPException(404, str(e)) from e
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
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

    @app.get("/api/signalements/{id_}/photo")
    def photo_signalement(id_: str) -> FileResponse:
        ligne = cx.execute("SELECT chemin FROM photos WHERE signalement_id = ?", (id_,)).fetchone()
        if ligne is None or not Path(ligne["chemin"]).is_file():
            raise HTTPException(404, "Aucune photographie disponible")
        return FileResponse(ligne["chemin"], media_type="image/jpeg",
                            headers={"Cache-Control": "private, no-store"})

    @app.get("/api/signalements")
    def statuts_appareil(appareil: str = Query(..., description="UUID de l'appareil")) -> list[dict]:
        return [r.model_dump(mode="json") for r in ing.statuts_appareil(appareil)]

    # ------------------------------------------------------------------ Laabal

    @app.get("/api/laabal/file")
    def file_laabal(limite: int = 1000) -> list[dict]:
        # Terrain d'abord : les vrais signalements (PWA) ne doivent jamais être coupés par la limite au profit du
        # jeu synthétique de démonstration.
        lignes = cx.execute(
            """SELECT id, lon, lat, cree_le, type_depot, volume, volume_m3, origine, motifs_json, score_priorite,
               photo_recue FROM signalements WHERE statut = 'a_verifier'
               ORDER BY origine = 'terrain' DESC, score_priorite DESC, cree_le LIMIT ?""", (limite if limite > 0 else -1,)  # ≤ 0 : sans limite (tableau de bord)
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
                    "volume": r["volume"], "volume_m3": r["volume_m3"], "cree_le": r["cree_le"], "equipe": r["equipe"],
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
            importes = import_intelligent.points_pour_plan(cx)
            if importes:  # points de regroupement importés (jeu du jury, mairie) : conservés comme points existants
                from app.params.models import Site

                pr = p.points_regroupement
                existants = [*pr.existants, *(Site(**x) for x in importes)]
                p = p.model_copy(update={"points_regroupement": pr.model_copy(update={"existants": existants})})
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

    @app.post("/api/plan/comparer-algorithmes")
    def comparer_algorithmes(demande: DemandePlan) -> dict:
        """Même scénario, deux optimiseurs : algorithmes de graphes explicites vs OR-Tools. Rien n'est enregistré."""
        if not verrou_plan.acquire(blocking=False):
            raise HTTPException(409, "Un recalcul est déjà en cours")
        try:
            resultats = []
            for algo in ("graphes", "ortools"):
                s = {**(demande.surcharges or {})}
                s["optimisation"] = {**s.get("optimisation", {}), "algorithme": algo}
                try:
                    p = charger(demande.scenario, s)
                except ErreurParametres as e:
                    raise HTTPException(422, str(e)) from e
                plan = plan_calcul.calculer(p, demande.scenario, cx, precedent=plan_calcul.dernier(cx),
                                            reseau_=_reseau_app())
                k = plan["indicateurs"]
                resultats.append({
                    "algorithme": algo, "duree_s": plan["duree_s"], "solveurs": plan["solveurs"],
                    "controles_ok": sum(c["ok"] for c in plan["controles"]), "controles": len(plan["controles"]),
                    "non_servis": len(plan["non_servis"]),
                    **{c: k.get(c) for c in ("collecte_t_j", "couverture_precollecte", "points", "camions_utilises_max",
                                             "km_j", "cout_j_fcfa", "cout_par_tonne_fcfa")},
                })
            return {"scenario": demande.scenario, "resultats": resultats}
        finally:
            verrou_plan.release()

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
                        "controles": len(pl.get("controles", [])),
                        # Réglages du plan : le tableau de bord retrouve un plan enregistré sans tous les télécharger.
                        "surcharges": pl.get("surcharges") or {}})
        return out

    @app.get("/api/plans/{id_}")
    def plan_par_id(id_: int) -> dict:
        r = cx.execute("SELECT id, plan_json FROM plans WHERE id = ?", (id_,)).fetchone()
        if not r:
            raise HTTPException(404, "Plan inconnu")
        return {"id": r["id"], **json.loads(r["plan_json"])}

    # ------------------------------------------------------------------ simulation

    def _preparer_simulation(demande: DemandeSimulation):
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
        from app.sim.executer import avec_evenements
        from app.sim.modele import Leviers

        p = avec_evenements(p, demande.evenements)
        horizon = demande.jours or p.simulation.duree_jours
        trop_tard = [e for e in p.simulation.evenements if e.jour > horizon]
        if trop_tard:
            raise HTTPException(422, f"Événement au jour {trop_tard[0].jour} : au-delà de l'horizon ({horizon} jours).")
        action = demande.intervention
        if action and action.jour > horizon:
            raise HTTPException(422, "La date de l’intervention dépasse l’horizon simulé.")
        if action and action.subvention_fcfa > p.abonnement.prix_mensuel_fcfa:
            raise HTTPException(422, "L’aide mensuelle dépasse le prix de l’abonnement.")
        leviers = Leviers(**action.model_dump(exclude={"jour"})) if action else None
        return plan, p, scenario, horizon, action, leviers

    @app.post("/api/simulation")
    def simuler(demande: DemandeSimulation) -> dict:
        """Simule un plan sur N jours (multi-agents, événements datés, graine fixe). Permet le « et si » : un plan
        calculé pour un scénario peut être simulé avec les paramètres d'un autre."""
        from app.sim.executer import simuler as lancer

        plan, p, scenario, _, action, leviers = _preparer_simulation(demande)
        resultat = lancer(p, plan, demande.jours, demande.repetitions, leviers=leviers,
                          jour_intervention=action.jour if action else 1)
        resultat["intervention"] = action.model_dump() if action else None
        resultat["scenario_parametres"] = scenario or "reference"
        return resultat

    @app.post("/api/simulation/geojson")
    def exporter_simulation(demande: DemandeExportSimulation) -> JSONResponse:
        """État simulé (premier tirage) au jour demandé, en GeoJSON ouvert : points de regroupement, dépotoirs
        et leur cycle de vie, tournées, secteurs et nouveaux quartiers, zones touchées par les pluies."""
        from app.geo.zone import arrondissements as charger_zones
        from app.sim.executer import etat_geojson, executer

        plan, p, scenario, horizon, action, leviers = _preparer_simulation(demande)
        jour = min(demande.jour or horizon, horizon)
        m, _ = executer(p, plan, jour, p.meta.graine, leviers, action.jour if action else 1)
        try:
            secteurs = charger_zones(p)
        except Exception:  # noqa: BLE001 - l'export reste utile sans les limites des secteurs
            secteurs = None
        corps = etat_geojson(m, secteurs, scenario or "reference")
        nom = f"simulation_plan{plan.get('id')}_{scenario or 'reference'}_jour{jour}.geojson"
        return JSONResponse(corps, media_type="application/geo+json",
                            headers={"Content-Disposition": f'attachment; filename="{nom}"'})

    # ------------------------------------------------------------------ IA : console d'événements en langage naturel

    @app.post("/api/ia/console")
    def console_evenements(demande: DemandeConsole) -> dict:
        """Texte libre → actions structurées (Claude, sinon règles locales) → événements de simulation.
        Aperçu seulement : rien n'est appliqué tant que l'utilisateur ne confirme pas."""
        import time as _time

        from app.ai.console import interpreter, resoudre
        from app.geo.zone import arrondissements as charger_zones

        t0 = _time.perf_counter()
        plan = None
        if demande.plan_id is not None:
            r = cx.execute("SELECT id, plan_json FROM plans WHERE id = ?", (demande.plan_id,)).fetchone()
            plan = {"id": r["id"], **json.loads(r["plan_json"])} if r else None
        plan = plan or plan_calcul.dernier(cx)
        actions, source, remarque = interpreter(demande.texte)
        res = resoudre(actions, params, plan, charger_zones(params), demande.jour, demande.jours)
        n = len(res.evenements)
        resume = (f"L'IA a détecté {n} perturbation{'s' if n > 1 else ''}. Confirmer l'injection dans la simulation ?"
                  if n else "Aucune perturbation exploitable détectée : reformulez (lieu, camion, volume, durée).")
        return {"actions": actions.model_dump(), "evenements": [e.model_dump(exclude_none=True) for e in res.evenements],
                "lignes": res.lignes, "avertissements": res.avertissements, "source": source, "remarque": remarque,
                "resume": resume, "duree_s": round(_time.perf_counter() - t0, 2)}

    # ------------------------------------------------------------------ IA : import intelligent d'un jeu inconnu

    @app.post("/api/import/intelligent")
    async def import_intelligent_route(request: Request, nom: str = Query("donnees.csv", max_length=200),
                                       appliquer: bool = Query(True)) -> dict:
        """CSV, Excel, GeoJSON/JSON, Shapefile (.zip) : lecture, association des colonnes, géocodage, intégration.
        Ne plante jamais : un fichier piégé ou illisible donne un rapport."""
        from app.geo.zone import arrondissements as charger_zones

        octets = await request.body()
        if len(octets) > 30 * 1024 * 1024:
            raise HTTPException(413, "Fichier trop lourd (30 Mo au plus)")
        return import_intelligent.importer(octets, nom, params, cx, ing, charger_zones(params), plan_calcul.dernier(cx),
                                           appliquer=appliquer)

    @app.get("/api/import/intelligent/donnees")
    def donnees_importees() -> dict:
        """Points de regroupement et zones importés (GeoJSON)."""
        return import_intelligent.donnees_importees(cx)

    @app.post("/api/import/intelligent/vider")
    def vider_imports() -> dict:
        """Retire les points et zones importés (les signalements restent : ils ont suivi le circuit commun)."""
        return import_intelligent.vider(cx)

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

    # ------------------------------------------------------------------ fond de carte hors ligne

    @app.get("/api/fond/carte.geojson")
    def fond_de_carte() -> Response:
        """Routes et contour de la commune tirés de l'instantané OSM local (si les tuiles en ligne manquent)."""
        from app.geo import fond

        try:
            contenu = fond.fichier(_reseau_app(), params)
        except FileNotFoundError as e:
            raise HTTPException(503, f"Réseau routier absent : {e}") from e
        return Response(contenu, media_type="application/geo+json",
                        headers={"Cache-Control": "public, max-age=86400"})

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
        try:
            return pont_pwa.synchroniser(cx, ing)
        except Exception as e:  # PWA distante injoignable, clé refusée… : message clair plutôt qu'une 500
            raise HTTPException(502, f"PWA injoignable ou refus : {e}") from e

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
                    pont_pwa.DERNIERE_ERREUR = None
                except Exception as e:  # noqa: BLE001 - la boucle ne doit jamais mourir
                    import logging

                    if str(e) != pont_pwa.DERNIERE_ERREUR:  # une ligne par panne, pas une toutes les 10 s
                        logging.getLogger("pont_pwa").warning("Synchronisation PWA en échec : %s", e)
                    pont_pwa.DERNIERE_ERREUR = str(e)
                _time.sleep(intervalle)

        threading.Thread(target=boucle, name="pont-pwa", daemon=True).start()

    # ------------------------------------------------------------------ exports de données ouvertes (tâche Codex n°1)

    from app.api import exports
    from app.api import prediction as routes_prediction
    from app.api import simulations as routes_simulations

    app.include_router(exports.router)
    app.include_router(routes_simulations.router)  # moteur multi-acteurs Mesa (tableau de scénarios)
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

    # ------------------------------------------------------------------ réglages de la mairie (flotte, coûts, budget)

    def _vue_reglages() -> dict:
        from app.params import reglages as rg

        def extrait(brut: dict) -> dict:
            return rg._extraire(brut)

        hypotheses = extrait(dict_effectif(avec_reglages=False))
        effectif = charger()
        valeurs = extrait(effectif.model_dump(mode="json"))
        lignes = {l["chemin"]: l for l in pdocs.inventaire(effectif)
                  if l["chemin"].split(".")[0] in rg.SECTIONS}
        return {"valeurs": valeurs, "hypotheses": hypotheses, "confirmes": list(effectif.meta.confirmes),
                "confirmables": list(rg.CONFIRMABLES), "modifie": bool(rg.lire()),
                "champs": {c: {k: l[k] for k in ("unite", "source", "statut", "description")} for c, l in lignes.items()},
                "historique": rg.journal()}

    @app.get("/api/parametres/reglages")
    def lire_reglages() -> dict:
        return _vue_reglages()

    @app.put("/api/parametres/reglages")
    def ecrire_reglages(demande: DemandeReglages, request: Request) -> dict:
        from app.params import reglages as rg

        u = getattr(request.state, "utilisateur", None) or {}
        try:
            rg.enregistrer({"flotte": demande.flotte, "budget": demande.budget}, demande.confirmes,
                           u.get("nom") or u.get("identifiant") or "anonyme", demande.motif)
        except ErreurParametres as e:
            raise HTTPException(422, str(e)) from e
        return _vue_reglages()

    @app.delete("/api/parametres/reglages")
    def reinitialiser_reglages(request: Request, motif: str = "") -> dict:
        from app.params import reglages as rg

        u = getattr(request.state, "utilisateur", None) or {}
        rg.reinitialiser(u.get("nom") or u.get("identifiant") or "anonyme", motif)
        return _vue_reglages()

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
