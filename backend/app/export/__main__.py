"""Jeu de données ouvert complet → data/open/ (ou --sortie).

    python -m app.export                 # dernier plan « reference » de la base (calculé s'il n'y en a pas)
    python -m app.export --plan 12       # un plan précis
    python -m app.export --signalements-seuls   # ancien comportement : signalements + brouillon OSM
"""

import argparse
import json
import sys
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile

from app import config, db
from app.export.ouvert import LICENCE, collection, document_osm


def ecrire(chemin: Path, contenu: bytes) -> None:
    with NamedTemporaryFile(dir=chemin.parent, delete=False) as fichier:
        temporaire = Path(fichier.name)
        try:
            fichier.write(contenu)
            fichier.close()
            temporaire.replace(chemin)
        finally:
            fichier.close()
            temporaire.unlink(missing_ok=True)


def main():
    options = argparse.ArgumentParser(description="Exporter le jeu de données ouvert")
    options.add_argument("--sortie", type=Path, default=config.OPEN_DIR)
    options.add_argument("--licence", default=LICENCE)
    options.add_argument("--plan", type=int, default=None, help="identifiant du plan (défaut : dernier « reference »)")
    options.add_argument("--signalements-seuls", action="store_true")
    args = options.parse_args()
    args.sortie.mkdir(parents=True, exist_ok=True)
    with closing(db.connecter()) as cx:
        if args.signalements_seuls:
            cx.execute("BEGIN")
            verifies = collection(cx, licence=args.licence)
            synthetiques = collection(cx, synthetique=True, licence=args.licence)
            for nom, jeu in [("signalements_verifies.geojson", verifies),
                             ("signalements_synthetiques.geojson", synthetiques)]:
                ecrire(args.sortie / nom, json.dumps(jeu, ensure_ascii=False, indent=2).encode("utf-8"))
                print(f"{nom} : {len(jeu['features'])} éléments")
            ecrire(args.sortie / "export_osm_a_examiner.osm", document_osm(verifies))
            return

        from app.export import jeu
        from app.plan import calcul

        reseau = calcul.reseau()
        plan = jeu.plan_de_reference(cx, args.plan)
        if plan is None:
            from app.params.loader import charger

            print("Aucun plan en base : calcul du plan de référence (non enregistré)…")
            plan = calcul.calculer(charger("reference"), "reference", cx, reseau_=reseau)
        jeux, paquet, texte, osm, erreurs = jeu.produire(cx, plan, reseau, args.licence)
    if erreurs:
        print("Jeu NON publié, erreurs de validation :", *erreurs[:20], sep="\n  - ")
        sys.exit(1)
    jeu.ecrire_dossier(args.sortie, jeux, paquet, texte, osm, ecrire)
    for nom, fc in jeux.items():
        print(f"{nom:36s} {len(fc['features']):6d} éléments ({fc['metadata']['origine']})")
    print(f"datapackage.json, LISEZMOI.md, export_osm_a_examiner.osm → {args.sortie}  (plan n°{plan.get('id')})")


if __name__ == "__main__":
    main()
