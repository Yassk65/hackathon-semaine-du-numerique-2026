"""Répétition AUTOMATIQUE de l'épreuve du jury, contre la plateforme en marche (http://127.0.0.1:8000).

    cd backend && .venv/Scripts/python ../data/prepare/repetition_jury.py [--url http://127.0.0.1:8000]

Rejoue ce que le jury fera, chronomètre chaque étape et affiche RÉUSSI / ÉCHEC :
 1. signalements piégés injectés → chacun traité comme attendu (rejet, mise à vérifier, 422…) ;
 2. import GeoJSON cassé → rapport, pas de plantage ;
 3. plan de référence → contrôles verts, < 30 s ;
 4. événements en direct (5 bennes en panne, pluies, grande voie revêtue fermée, nouveau quartier)
    → plan cohérent, < 30 s, voie fermée jamais empruntée, quartier desservi ;
 5. diagnostic et arbitrage de crise ;
 6. site confirmé par Laabal → présent dans une tournée au recalcul suivant ;
 7. simulation 90 jours ; 8. exports de données ouvertes ; 9. pont PWA (si son backend tourne).

⚠️ Modifie la base de la plateforme (pièges, décisions, plans) : à lancer sur une base de démo,
puis `.\\demo.ps1 -Reinitialiser` pour repartir propre avant le passage devant le jury.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "backend"))

from app.params.loader import charger
from app.synth.generate import pieges

# Voie principale revêtue (OSM primary, ~2,4 km, au sud du centre) : le « clic » du jury. Quartier au nord-est.
CLIC_VOIE = (-1.52406, 12.34797)
QUARTIER = [[-1.452, 12.408], [-1.432, 12.408], [-1.432, 12.424], [-1.452, 12.424]]
resultats: list[tuple[str, bool, float, str]] = []


def etape(nom: str):
    def deco(fonction):
        def lancer(*a, **k):
            t0 = time.perf_counter()
            try:
                ok, detail = fonction(*a, **k)
            except Exception as e:  # noqa: BLE001 — une étape en échec ne doit pas arrêter la répétition
                ok, detail = False, f"{type(e).__name__} : {e}"
            duree = time.perf_counter() - t0
            resultats.append((nom, ok, duree, detail))
            print(f"{'RÉUSSI' if ok else 'ÉCHEC '} {duree:6.1f} s  {nom} — {detail}", flush=True)
            return ok
        return lancer
    return deco


def controles(plan: dict) -> tuple[bool, str]:
    rouges = [c["nom"] for c in plan["controles"] if not c["ok"] and c["nom"] != "Tous les besoins servis"]
    return not rouges, ("contrôles verts" if not rouges else "contrôles rouges : " + ", ".join(rouges))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--pwa", default="http://127.0.0.1:8001")
    args = ap.parse_args()
    from connexion_plateforme import client

    api = client(args.url)
    etat: dict = {}

    @etape("API joignable")
    def sante():
        r = api.get("/api/sante")
        return r.status_code == 200, r.text

    @etape("Signalements piégés")
    def pieges_jury():
        cas = pieges(charger(), datetime.now(UTC))
        # Identifiants neufs à chaque répétition (les pièges ont une graine fixe), en gardant la même
        # correspondance pour un même identifiant : les cas « renvoi » et « conflit » restent valables.
        nouveaux: dict[str, str] = {}
        for c in cas:
            props = c["feature"].get("properties") if isinstance(c["feature"], dict) else None
            # Un même objet peut servir deux fois (renvoi identique) : ne pas renommer un identifiant déjà neuf.
            if isinstance(props, dict) and "id" in props and props["id"] not in nouveaux.values():
                props["id"] = nouveaux.setdefault(props["id"], str(uuid.uuid4()))
        echecs = []
        for c in cas:
            r = api.post("/api/signalements", json=c["feature"])
            corps = r.json()
            att = c["attendu"]
            ok = r.status_code == att["http"] or (att["http"] == 201 and r.status_code == 200)
            if ok and "motif" in att:
                codes = [m["code"] for m in corps.get("motifs", [])] + [corps.get("code")]
                ok = att["motif"] in codes
            if ok and "statut" in att and r.status_code != 200:
                ok = corps.get("statut") == att["statut"]
            if not ok:
                echecs.append(f"{c['nom']} ({r.status_code})")
        return not echecs, f"{len(cas) - len(echecs)}/{len(cas)} conformes" + (f" ; écarts : {echecs[:5]}" if echecs else "")

    @etape("Import GeoJSON cassé")
    def import_casse():
        r = api.post("/api/import", content=b'{"type": "FeatureCollection", "features": [{"type": "Feat',
                     params={"source": "piege.geojson"})
        return r.status_code == 200 and r.json()["lisible"] is False, r.json().get("message", "")[:80]

    @etape("Plan de référence")
    def reference():
        plan = api.post("/api/plan/calculer", json={"scenario": "reference"}).json()
        etat["reference"] = plan
        ok, detail = controles(plan)
        return ok and plan["duree_s"] < 30, f"{plan['duree_s']} s, {plan['indicateurs']['collecte_t_j']} t/j, {detail}"

    @etape("Événements en direct")
    def evenements():
        voie = api.get("/api/reseau/troncon", params={"lon": CLIC_VOIE[0], "lat": CLIC_VOIE[1]}).json()
        base = api.get("/api/parametres", params={"scenario": "reference"}).json()
        types = [{**t, "en_panne": 5 if t["type"] == "benne_tasseuse" else t["en_panne"]} for t in base["flotte"]["types"]]
        surcharges = {
            "flotte": {"types": types},
            "reseau": {"saison": "pluies", "troncons_fermes": [voie["way_id"]]},
            "quartiers_ajoutes": [{"nom": "Quartier du jury", "population": 30000, "polygone": QUARTIER}],
        }
        plan = api.post("/api/plan/calculer", json={"scenario": "reference", "surcharges": surcharges}).json()
        etat["crise"] = plan
        ok, detail = controles(plan)
        servi = sum(p["population"] for p in plan["points"] if p["zone"] == "Quartier du jury")
        ok = ok and plan["duree_s"] < 30 and servi > 0 and plan["indicateurs"]["camions_disponibles"] == 25             and voie["revetu"]
        return ok, (f"{plan['duree_s']} s ; voie {voie['way_id']} ({voie['classe']}, "
                    f"{'revêtue' if voie['revetu'] else 'non revêtue'}) fermée ; quartier : {servi} hab. desservis ; {detail}")

    @etape("Diagnostic de crise")
    def diagnostic():
        d = api.get("/api/ia/diagnostic", params={"plan_id": etat["crise"]["id"]}).json()
        codes = {c["code"] for c in d["constats"]}
        return "FLOTTE_REDUITE" in codes, d["resume"][:150]

    @etape("Arbitrage NSGA-II")
    def arbitrage():
        a = api.post("/api/ia/arbitrage", json={"plan_id": etat["crise"]["id"]}).json()
        return bool(a["front"]) and a["duree_s"] < 20, f"{len(a['front'])} compromis en {a['duree_s']} s ; {a['explication'][:110]}"

    @etape("Site confirmé intégré à une tournée")
    def site_confirme():
        # Un dossier SYNTHÉTIQUE : la répétition ne décide jamais sur un vrai signalement terrain.
        cible = next(f for f in api.get("/api/laabal/file", params={"limite": -1}).json()
                     if not f["motifs"] and f["origine"] == "synthetique")
        r = api.post(f"/api/signalements/{cible['id']}/decision",
                     json={"decision": "confirmer", "motif": "Répétition jury", "equipe": "Laabal test"})
        if r.status_code != 200:
            return False, r.text[:100]
        plan = api.post("/api/plan/calculer", json={"scenario": "reference"}).json()
        etat["reference"] = plan
        arrets = [a for j in plan["jours"] for t in j["tournees"] for a in t["arrets"] if a["type"] == "depotoir"]
        trouve = any(abs(a["lon"] - cible["lon"]) < 1e-6 and abs(a["lat"] - cible["lat"]) < 1e-6 for a in arrets)
        return trouve, f"dossier {cible['id'][:8]} confirmé ; {len(arrets)} dépotoir(s) dans les tournées ; {plan['duree_s']} s"

    @etape("Simulation 90 jours")
    def simulation():
        s = api.post("/api/simulation", json={"plan_id": etat["reference"]["id"]}).json()
        syn = s["synthese"]
        return s["duree_s"] < 10, (f"{s['duree_s']} s ; collecte {syn['part_collectee']['moyenne']:.0%}, "
                                   f"dépôts sauvages {syn['evolution_stock_sauvage']['moyenne']:+.0%}")

    @etape("Exports de données ouvertes")
    def exports():
        codes = [api.get(f"/api/export/{n}").status_code for n in
                 ("signalements_verifies.geojson", "signalements_synthetiques.geojson", "osm_a_examiner.osm")]
        inv = api.get("/api/export/inventaire", timeout=120)
        z = api.get("/api/export/jeu_ouvert.zip", timeout=120)
        ok = codes == [200, 200, 200] and inv.status_code == 200 and inv.json()["valide"] and z.status_code == 200
        detail = str(codes)
        if inv.status_code == 200:
            detail += " ; " + ", ".join(f"{f['nom'].removesuffix('.geojson')} {f['elements']}" for f in inv.json()["fichiers"])
        return ok, detail + f" ; zip {len(z.content) // 1024} Ko"

    @etape("Pont PWA")
    def pont():
        try:
            httpx.get(f"{args.pwa}/api/health", timeout=3).raise_for_status()
        except Exception:  # noqa: BLE001
            return True, "backend PWA absent : étape ignorée (lancer .\\demo.ps1 pour l'inclure)"
        if api.get("/api/pont-pwa/etat").json().get("mode") == "http":
            return True, "pont vers la PWA déployée : étape ignorée (la répétition n'écrit pas chez elle)"
        b = api.post("/api/pont-pwa/synchroniser").json()
        return b.get("erreurs", 1) == 0, json.dumps({k: b[k] for k in ("lus", "transferes", "photos", "statuts_renvoyes")})

    for f in (sante, pieges_jury, import_casse, reference, evenements, diagnostic, arbitrage, site_confirme,
              simulation, exports, pont):
        ok = f()
        if f is sante and not ok:
            break

    total = sum(r[2] for r in resultats)
    echecs = [r[0] for r in resultats if not r[1]]
    print(f"\n{len(resultats) - len(echecs)}/{len(resultats)} étapes réussies en {total:.0f} s"
          + (f" — ÉCHECS : {', '.join(echecs)}" if echecs else " — prêt pour le jury."))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
