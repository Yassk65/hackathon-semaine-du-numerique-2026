"""Rapport et figures reproductibles à partir des sorties du planificateur."""

import math
import re
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

from app import config
from app.params.loader import charger
from app.plan import calcul
from app.sim.executer import simuler

COULEURS = ["#2a78d6", "#eb6834", "#1baf7a"]


def nombre(valeur, decimales=0):
    return f"{valeur:,.{decimales}f}".replace(",", " ").replace(".", ",")


def texte_fr(texte):
    # Les diagnostics peuvent déjà utiliser une virgule décimale ou des espaces de groupement.
    texte = re.sub(
        r"(?<![\w,])\d+(?:\.\d+)?(?![\w,])", lambda m: nombre(float(m[0]), len(m[0].partition(".")[2])), texte
    )
    return re.sub(r"(?<=\d)\s*%", " %", texte)


def figure(chemin, series, titre, barres=False):
    hauteur = 295 + 20 * len(series)
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox=f"0 0 720 {hauteur}")

    def texte(x, y, contenu):
        ET.SubElement(
            svg, "text", x=str(x), y=str(y), fill="#374151", attrib={"font-size": "13"}
        ).text = contenu

    texte(18, 24, titre)
    maximum = max(1, max(max(valeurs) for valeurs in series.values()))
    ordre = 10 ** math.floor(math.log10(maximum / 4))
    pas = next(n * ordre for n in (1, 2, 5, 10) if n * ordre >= maximum / 4)
    intervalles = math.ceil(maximum / pas)
    plafond = intervalles * pas
    for i in range(intervalles + 1):
        y = 236 - i * 192 / intervalles
        ET.SubElement(svg, "line", x1="66", x2="695", y1=str(y), y2=str(y), stroke="#ddd")
        texte(5, y + 4, nombre(pas * i, max(0, -math.floor(math.log10(pas)))))
    for i, (nom, valeurs) in enumerate(series.items()):
        couleur = COULEURS[i % 3]
        if barres:
            largeur = 600 / len(series)
            h = 192 * valeurs[0] / plafond
            ET.SubElement(
                svg,
                "rect",
                x=str(75 + i * largeur),
                y=str(236 - h),
                width=str(largeur * 0.8),
                height=str(h),
                fill=couleur,
            )
        else:
            coords = " ".join(
                f"{66 + 629 * j / max(len(valeurs) - 1, 1):.1f},{236 - 192 * v / plafond:.1f}"
                for j, v in enumerate(valeurs)
            )
            ET.SubElement(
                svg, "polyline", points=coords, fill="none", stroke=couleur, attrib={"stroke-width": "2"}
            )
        ET.SubElement(svg, "rect", x="66", y=str(278 + 20 * i), width="14", height="3", fill=couleur)
        texte(88, 284 + 20 * i, nom)
    if not barres:
        texte(66, 257, "Jour 1")
        texte(630, 257, f"Jour {len(next(iter(series.values())))}")
    ET.ElementTree(svg).write(chemin, encoding="utf-8", xml_declaration=True)


def generer(cx, scenarios, jours=90, sortie=None, reseau=None, parametres=charger):
    sortie = Path(sortie or config.ROOT / "docs/rapport")
    figures = sortie / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    precedent = None
    lignes = [
        "## Démarche",
        f"Placement des points et calcul des tournées, puis simulation multi-acteurs sur {jours} jours.",
        "## Paramètres clés à vérifier",
        "| Scénario | Population | Budget mensuel (FCFA) | Saison |",
        "|---|---:|---:|---|",
    ]
    synthese = [
        "## Comparaison des scénarios",
        "| Scénario | Collecte planifiée (t/j) | Couverture | Collecte simulée totale (t), moyenne [P10–P90] |",
        "|---|---:|---:|---:|",
    ]
    details, stocks, collectes = [], {}, {}
    for nom in scenarios:
        p = parametres(nom)
        libelle = p.meta.nom
        plan = calcul.calculer(p, nom, cx, precedent=precedent, reseau_=reseau)
        precedent = plan
        sim = simuler(p, plan, jours=jours)
        try:
            from app.ai.diagnostic import diagnostiquer
        except ImportError:
            diagnostic = "Diagnostic indisponible."
        else:
            diagnostic = diagnostiquer(plan, p, reseau=reseau)["resume"]
        saison = "Pluies" if p.reseau.saison == "pluies" else "Sèche"
        lignes.append(
            f"| {libelle} | {nombre(p.population.total)} | {nombre(p.budget.mensuel_fcfa)} | {saison} |"
        )
        v = sim["synthese"]["dechets_collectes_t"]
        k = plan["indicateurs"]
        synthese.append(
            f"| {libelle} | {nombre(k['collecte_t_j'], 1)} | {nombre(100 * k['couverture_precollecte'], 1)} % | "
            f"{nombre(v['moyenne'])} [{nombre(v['p10'])}–{nombre(v['p90'])}] |"
        )
        stocks[libelle] = sim["indicateurs"]["stock_sauvage_m3"]["moyenne"]
        collectes[libelle] = [v["moyenne"]]
        details.extend(
            [
                f"## {libelle}",
                "### Contrôles de cohérence",
                *[
                    f"- {c['nom']} · {'OK' if c['ok'] else 'Écart'} · {texte_fr(c['detail'])}"
                    for c in plan["controles"]
                ],
                "### Besoins non servis par raison",
            ]
        )
        raisons = Counter(i["raison"] for i in plan["non_servis"])
        details.extend(
            [
                f"- {texte_fr(raison)} · {nombre(n)} entrée{'s' if n > 1 else ''}"
                for raison, n in raisons.items()
            ]
            or ["Aucun besoin non servi."]
        )
        points = {pt["id"]: pt for pt in plan["points"] if pt["zone"] == "Baskuy"}
        details.extend(
            [
                "### Plan de Baskuy",
                f"{nombre(len(points))} points · {nombre(sum(pt['volume_m3_j'] for pt in points.values()), 1)} m³/j affectés.",
                "",
            ]
        )
        for j in plan["jours"]:
            for t in j["tournees"]:
                visites = [a for a in t["arrets"] if a["type"] == "point" and a["nom"] in points]
                if visites:
                    charge = sum(a["charge_t"] for a in visites)
                    details.append(
                        f"- Jour {j['jour'] + 1} · {t['camion']} · {len(visites)} arrêt{'s' if len(visites) > 1 else ''} à Baskuy · {nombre(charge, 2)} t."
                    )
        details.extend(
            [
                "### Diagnostic",
                texte_fr(diagnostic),
                "### Hypothèses",
                *[f"- {texte_fr(h)}" for h in sim["hypotheses"]],
            ]
        )
    figure(figures / "stocks.svg", stocks, "Stock de dépôts sauvages estimé (m³)")
    figure(figures / "collecte.svg", collectes, "Collecte totale simulée (t)", True)
    premier = next(iter(collectes))
    bilan = f"Sur {jours} jours, le scénario « {premier} » atteint une collecte simulée moyenne de **{nombre(collectes[premier][0])} t**."
    if len(collectes) > 1:
        maxi = max(collectes, key=lambda s: collectes[s][0])
        mini = min(collectes, key=lambda s: collectes[s][0])
        ecart = collectes[maxi][0] - collectes[mini][0]
        if ecart:
            bilan += f" L’écart entre « {maxi} » et « {mini} » atteint **{nombre(ecart)} t** sur la période."
    sections = [
        "# Gestion des déchets de Ouagadougou",
        "## Synthèse",
        bilan,
        *lignes,
        *synthese,
        "",
        "![Stock journalier](figures/stocks.svg)",
        "",
        "![Collecte](figures/collecte.svg)",
        *details,
        "## Limites",
        "Résultats estimés. Les intervalles P10–P90 décrivent la dispersion des simulations sous les hypothèses retenues.",
    ]
    (sortie / "RAPPORT.md").write_text(
        re.sub(
            r"\n{3,}", "\n\n", "\n".join(("\n" + s + "\n") if s.startswith("#") else s for s in sections)
        ).strip()
        + "\n",
        encoding="utf8",
    )
