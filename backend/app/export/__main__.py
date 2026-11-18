import argparse
import json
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
    options = argparse.ArgumentParser(description="Exporter les signalements ouverts")
    options.add_argument("--sortie", type=Path, default=config.OPEN_DIR)
    options.add_argument("--licence", default=LICENCE)
    args = options.parse_args()
    args.sortie.mkdir(parents=True, exist_ok=True)
    with closing(db.connecter()) as cx:
        cx.execute("BEGIN")
        verifies = collection(cx, licence=args.licence)
        synthetiques = collection(cx, synthetique=True, licence=args.licence)
    for nom, jeu in [("signalements_verifies.geojson", verifies), ("signalements_synthetiques.geojson", synthetiques)]:
        ecrire(args.sortie / nom, json.dumps(jeu, ensure_ascii=False, indent=2).encode("utf-8"))
        print(f"{nom} : {len(jeu['features'])} éléments")
    ecrire(args.sortie / "export_osm_a_examiner.osm", document_osm(verifies))
    print(f"export_osm_a_examiner.osm : {len(verifies['features'])} éléments")


if __name__ == "__main__":
    main()
