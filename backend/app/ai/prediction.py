"""Prévision à 30 jours des signalements par maille de demande."""

import json
from contextlib import closing
from datetime import UTC, datetime
from functools import lru_cache
from threading import Lock
from time import perf_counter
from uuid import uuid4

import numpy as np
from scipy.spatial import cKDTree
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold

from app import config, db
from app.geo.reseau import CLASSES_HABITAT
from app.geo.util import ProjectionLocale
from app.geo.zone import arrondissements, perimetre
from app.params.loader import charger
from app.plan import calcul
from app.plan.demande import estimer

MIN_POSITIFS = 30
LOIN = 100_000
VARIABLES = [
    "densite",
    "voirie_residentielle_m",
    "part_non_revetue",
    "distance_revetue",
    "distance_regroupement",
    "non_servie",
    "distance_marche",
    "distance_ecole",
    "distance_decharge",
    "lieux_500m",
    "maille_7j",
    "voisins_7j",
    "maille_30j",
    "voisins_30j",
    "pluies",
]
AVERT = "Foyers synthétiques tirés au hasard. Une bonne AUC ne démontre aucune capacité prédictive sur le terrain."

# Un seul contexte géographique chaud, remplacé dès que la grille ou la source change.
_cache = None
_verrou = Lock()


def fixes_inference(params, demande, r):
    global _cache
    fichiers = sorted(config.SNAPSHOTS_DIR.glob("lieux_*.geojson"))
    source = (fichiers[-1], fichiers[-1].stat().st_mtime_ns) if fichiers else None
    cle = (
        tuple(params.zone.bbox),
        params.optimisation.taille_maille_m,
        params.reseau.saison,
        source,
        demande.lon.tobytes(),
        demande.lat.tobytes(),
        demande.population.tobytes(),
    )
    with _verrou:
        if _cache is None or _cache[0] is not r or _cache[1] != cle:
            _cache = (r, cle, variables_fixes(params, demande, r, lieux()))
        return _cache[2]


def jour(date):
    return datetime.fromisoformat(date).timestamp() / 86400


def observations(cx):
    return cx.execute("""SELECT lon, lat, cree_le, recu_le, volume_m3, origine FROM signalements
                         WHERE statut != 'rejete' ORDER BY cree_le""").fetchall()


def contexte(params, reseau):
    r = reseau if reseau is not None else calcul.reseau()
    return r, estimer(params, r, perimetre(params)[0], arrondissements(params))


def projection(params):
    o, s, e, n = params.zone.bbox
    return ProjectionLocale((o + e) / 2, (s + n) / 2)


def xy(proj, lon, lat):
    return np.column_stack(proj.xy(lon, lat))


def distance(points, cibles):
    return cKDTree(cibles).query(points)[0] if len(cibles) else np.full(len(points), LOIN)


def lieux():
    fichiers = sorted(config.SNAPSHOTS_DIR.glob("lieux_*.geojson"))
    return json.loads(fichiers[-1].read_text(encoding="utf8"))["features"] if fichiers else []


def variables_fixes(params, demande, r, sites):
    proj = projection(params)
    points = xy(proj, demande.lon, demande.lat)
    x = np.zeros((len(points), len(VARIABLES)))
    x[:, 0] = demande.population / (params.optimisation.taille_maille_m / 1000) ** 2
    # Un seul segment physique indépendamment du sens de circulation.
    _, idx = np.unique(
        np.column_stack((np.minimum(r.u, r.v), np.maximum(r.u, r.v), r.way_id)), axis=0, return_index=True
    )
    u, v = r.u[idx], r.v[idx]
    milieux = xy(proj, (r.lon[u] + r.lon[v]) / 2, (r.lat[u] + r.lat[v]) / 2)
    residentiel = (
        np.isin(r.classe[idx], list(CLASSES_HABITAT)) if r.classe is not None else np.zeros(len(idx), bool)
    )
    long = r.longueur_m[idx]
    for i, js in enumerate(cKDTree(milieux).query_ball_point(points, 500)):
        if js:
            ids = np.asarray(js)
            x[i, 1] = long[ids[residentiel[ids]]].sum()
            x[i, 2] = long[ids[r.revetement[idx[ids]] == 1]].sum() / max(long[ids].sum(), 1)
    x[:, 3] = distance(points, milieux[r.revetement[idx] == 0])
    groupes = [[], [], [], []]
    for f in sites:
        p = f["properties"]
        if f["geometry"]["type"] != "Point":
            continue
        pos = proj.xy(*f["geometry"]["coordinates"][:2])
        groupes[3].append(pos)
        for g, ok in enumerate(
            [p.get("amenity") == "marketplace", p.get("amenity") == "school", p.get("landuse") == "landfill"]
        ):
            if ok:
                groupes[g].append(pos)
    for i in range(3):
        x[:, 6 + i] = distance(points, groupes[i])
    if groupes[3]:
        x[:, 9] = cKDTree(groupes[3]).query_ball_point(points, 500, return_length=True)
    x[:, -1] = params.reseau.saison == "pluies"
    return x, points


def evenements(params, points, lignes):
    """Affectation uniquement à l'intérieur d'une maille existante."""
    proj = projection(params)
    positions = xy(proj, [r["lon"] for r in lignes], [r["lat"] for r in lignes])
    dist, indices = cKDTree(points).query(positions, p=np.inf)
    indices[dist > params.optimisation.taille_maille_m / 2] = -1
    return (
        positions,
        indices,
        np.array([jour(r["cree_le"]) for r in lignes]),
        np.array([jour(r["recu_le"]) for r in lignes]),
        np.array([r["volume_m3"] for r in lignes]),
    )


def variables(params, demande, fixes, points, ev, ref, plan):
    x = fixes.copy()
    pos, ids, dates, recus, _ = ev
    actif = plan if plan and plan.get("calcule_le") and jour(plan["calcule_le"]) <= ref else {}
    proj = projection(params)
    x[:, 4] = distance(points, [proj.xy(p["lon"], p["lat"]) for p in actif.get("points", [])])
    x[:, 5] = np.isin(demande.zone, [p.get("zone") for p in actif.get("non_servis", [])])
    for colonne, duree in [(10, 7), (12, 30)]:
        masque = (dates > ref - duree) & (dates <= ref) & (recus <= ref)
        x[:, colonne] = np.bincount(ids[masque & (ids >= 0)], minlength=len(x))
        if masque.any():
            x[:, colonne + 1] = cKDTree(pos[masque]).query_ball_point(points, 500, return_length=True)
    return x


def provenance(lignes):
    if not lignes:
        return "aucune"
    origines = [r["origine"] for r in lignes]
    if origines.count("synthetique") > len(lignes) / 2:
        return "synthetiques"
    return "terrain" if set(origines) == {"terrain"} else "mixtes"


def densite(x, plafond):
    return np.clip(x / max(plafond, 1e-12), 0, 1)


def ajuster(x, y, graine, volume=False):
    from lightgbm import LGBMClassifier, LGBMRegressor

    classe = LGBMRegressor if volume else LGBMClassifier
    modele = classe(n_estimators=40, num_leaves=12, random_state=graine, n_jobs=2, verbosity=-1)
    return modele.fit(x, y).booster_


def valider(x, y, plis, graine):
    reels, ia, base = [], [], []
    for train, test in plis:
        if not len(train) or not len(test) or len(np.unique(y[train])) < 2:
            continue
        m = ajuster(x[train], y[train], graine)
        reels.extend(y[test])
        ia.extend(m.predict(x[test], num_threads=2))
        base.extend(densite(x[test, 0], x[train, 0].max()))
    if not reels:
        return None

    def scores(p):
        return {
            "auc": float(roc_auc_score(reels, p)) if len(set(reels)) > 1 else None,
            "brier": float(brier_score_loss(reels, p)),
        }

    return {"exemples_test": len(reels), "lightgbm": scores(ia), "densite": scores(base)}


def entrainer(params, cx, reseau=None, plan=None):
    debut = perf_counter()
    r, d = contexte(params, reseau)
    lignes = observations(cx)
    fixes, points = variables_fixes(params, d, r, lieux())
    ev = evenements(params, points, lignes)
    _, ids, dates, recus, volumes = ev
    maintenant = datetime.now(UTC).timestamp() / 86400
    fin = min(maintenant, dates.max()) if len(dates) else maintenant
    refs = np.arange(max(dates.min(), fin - 210), fin - 30 + 1e-9, 7) if len(dates) else []
    cible, quantites, matrices = [], [], []
    plan = plan if plan is not None else calcul.dernier(cx)
    for ref in refs:
        masque = (dates > ref) & (dates <= ref + 30) & (recus <= maintenant) & (ids >= 0)
        cible.append(np.bincount(ids[masque], minlength=d.n) > 0)
        quantites.append(np.bincount(ids[masque], weights=volumes[masque], minlength=d.n) / 30)
        matrices.append(variables(params, d, fixes, points, ev, ref, plan))
    positifs = int(np.any(cible, axis=0).sum()) if cible else 0
    source = provenance(lignes)
    rapport = {
        "methode": "repli_densite",
        "origine": "estimee",
        "donnees_entrainement": source,
        "avertissement": AVERT if source == "synthetiques" else "",
        "variables": VARIABLES,
        "mailles": d.n,
        "positives_distinctes": positifs,
        "dates_reference": len(refs),
        "temporelle": None,
        "spatiale": None,
        "importance": [],
    }
    dossier = config.CACHE_DIR / "modeles"
    dossier.mkdir(parents=True, exist_ok=True)
    generation = uuid4().hex
    if positifs >= MIN_POSITIFS and len(np.unique(cible)) == 2:
        x, y = np.vstack(matrices), np.concatenate(cible)
        t = np.repeat(refs, d.n)
        seuil = refs[int(0.75 * len(refs))]
        rapport["temporelle"] = valider(
            x, y, [(np.flatnonzero(t + 30 <= seuil), np.flatnonzero(t >= seuil))], params.meta.graine
        )
        blocs = np.unique(np.floor(points / 1500), axis=0, return_inverse=True)[1].ravel()
        if len(set(blocs)) >= 2:
            plis = GroupKFold(min(3, len(set(blocs)))).split(x, y, np.tile(blocs, len(refs)))
            rapport["spatiale"] = valider(x, y, plis, params.meta.graine)
        classif = ajuster(x, y, params.meta.graine)
        reg = ajuster(x, np.concatenate(quantites), params.meta.graine, True)
        for nom, modele in [("proba", classif), ("volume", reg)]:
            modele.save_model(str(dossier / f"{generation}-{nom}.txt"))
        rapport.update(
            methode="lightgbm",
            generation=generation,
            importance=[
                {"variable": VARIABLES[i], "gain": float(g)}
                for i, g in sorted(enumerate(classif.feature_importance("gain")), key=lambda p: -p[1])
            ],
        )
    rapport["entrainement_s"] = round(perf_counter() - debut, 4)
    debut = perf_counter()
    if rapport["methode"] == "lightgbm":
        classif.predict(matrices[-1], num_threads=2)
        reg.predict(matrices[-1], num_threads=2)
    else:
        densite(d.population, d.population.max(initial=0)) * d.volume_m3_j
    rapport["inference_modele_ms"] = round((perf_counter() - debut) * 1000, 3)
    temporaire = dossier / f"{generation}.tmp"
    temporaire.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf8")
    temporaire.replace(dossier / "validation.json")
    return rapport


@lru_cache(maxsize=2)
def lire_modeles(dossier, generation):
    from lightgbm import Booster
    from lightgbm.basic import LightGBMError

    try:
        modeles = tuple(
            Booster(model_file=str(dossier / f"{generation}-{nom}.txt")) for nom in ("proba", "volume")
        )
    except LightGBMError as exc:
        raise ValueError("Modèle illisible") from exc
    if any(m.num_feature() != len(VARIABLES) for m in modeles):
        raise ValueError("Nombre de variables incompatible")
    return modeles


def _inference(params, demande, cx, reseau, plan, contributions=False):
    dossier = config.CACHE_DIR / "modeles"
    try:
        meta = json.loads((dossier / "validation.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        meta = {}
    modeles = None
    if meta.get("variables") == VARIABLES and meta.get("methode") == "lightgbm":
        try:
            modeles = lire_modeles(dossier, meta["generation"])
        except (OSError, KeyError, ValueError, RuntimeError):
            pass
    source = meta.get("donnees_entrainement") or provenance(observations(cx))
    sortie = {
        "origine": "estimee",
        "donnees_entrainement": source,
        "avertissement": AVERT if source == "synthetiques" else "",
        "importance": meta.get("importance", []) if modeles else [{"variable": "densite"}],
    }
    if not modeles:
        p = densite(demande.population, demande.population.max(initial=0))
        return {
            **sortie,
            "proba": p,
            "volume_m3_j": p * demande.volume_m3_j,
            "methode": "repli_densite",
        }, None
    r = reseau if reseau is not None else calcul.reseau()
    fixes, points = fixes_inference(params, demande, r)
    ev = evenements(params, points, observations(cx))
    x = variables(
        params,
        demande,
        fixes,
        points,
        ev,
        datetime.now(UTC).timestamp() / 86400,
        plan if plan is not None else calcul.dernier(cx),
    )
    m, reg = modeles
    return {
        **sortie,
        "proba": m.predict(x, num_threads=2),
        "volume_m3_j": np.maximum(0, reg.predict(x, num_threads=2)),
        "methode": "lightgbm",
    }, (m, x) if contributions else None


def predire(params, demande, cx, reseau=None, plan=None):
    return _inference(params, demande, cx, reseau, plan)[0]


def contributions(resultat, contexte_modele, indices):
    if contexte_modele is None:
        return [
            {
                "indice": int(i),
                "contributions": [{"variable": "densite", "valeur": float(resultat["proba"][i])}],
            }
            for i in indices
        ]
    if not len(indices):
        return []
    m, x = contexte_modele
    lignes = m.predict(x[indices], pred_contrib=True, num_threads=2)[:, :-1]
    return [
        {
            "indice": int(i),
            "contributions": [
                {"variable": VARIABLES[j], "valeur": float(ligne[j])} for j in np.argsort(-abs(ligne))[:3]
            ],
        }
        for i, ligne in zip(indices, lignes, strict=True)
    ]


def expliquer(params, demande, indices, cx, reseau=None, plan=None):
    resultat, modele = _inference(params, demande, cx, reseau, plan, True)
    return contributions(resultat, modele, indices)


if __name__ == "__main__":
    with closing(db.connecter()) as connexion:
        print(json.dumps(entrainer(charger(), connexion), ensure_ascii=False, indent=2))
