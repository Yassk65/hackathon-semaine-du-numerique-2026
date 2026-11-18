import argparse
from contextlib import closing

from app import db
from app.rapport.generer import generer


def main():
    parseur = argparse.ArgumentParser()
    parseur.add_argument("--scenarios", default="reference,crise_jury,saison_pluies")
    noms = [s.strip() for s in parseur.parse_args().scenarios.split(",") if s.strip()]
    if not noms:
        parseur.error("Choisir au moins un scénario")
    with closing(db.connecter()) as cx:
        generer(cx, noms)


if __name__ == "__main__":
    main()
