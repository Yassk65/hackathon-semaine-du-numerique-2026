from contextlib import closing
from xml.etree import ElementTree as ET

from app import db
from app.rapport.generer import figure, generer, nombre
from tests.test_plan import grille, params


def test_rapport_local(tmp_path):
    with closing(db.connecter(":memory:")) as cx:
        generer(cx, ["reference"], jours=10, sortie=tmp_path, reseau=grille(), parametres=lambda _: params())
    texte = (tmp_path / "RAPPORT.md").read_text(encoding="utf8")
    assert texte.index("## Synthèse") < texte.index("## Démarche")
    assert params().meta.nom in texte
    for titre in [
        "Démarche",
        "Paramètres",
        "Comparaison",
        "Contrôles",
        "Besoins non servis",
        "Baskuy",
        "Limites",
        "Hypothèses",
    ]:
        assert titre in texte
    for nom in ["stocks", "collecte"]:
        assert ET.parse(tmp_path / f"figures/{nom}.svg").getroot().tag.endswith("}svg")


def test_graduations_et_nombres(tmp_path):
    assert nombre(12345.6, 1) == "12 345,6"
    chemin = tmp_path / "collecte.svg"
    figure(chemin, {"Référence": [48773]}, "Collecte totale (t)", barres=True)
    textes = [t.text for t in ET.parse(chemin).iterfind(".//{*}text")]
    assert textes[1:5] == ["0", "20 000", "40 000", "60 000"]
    assert "Référence" in textes
