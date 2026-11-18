"""Simulation multi-agents de l'assainissement (Mesa 3), pas journalier, événements datés, graine fixe.

Agents (spécification « moteur de simulation et d'optimisation ») :
- Ménages : agrégats par voisinage d'un point de regroupement (îlots), calculés ensemble (vectorisés) ;
- Pré-collecteurs : équipes par zone (charrettes, tricycles, camionnettes) ;
- Points de regroupement, Camions : un agent chacun ;
- Brigade Laabal ; Mairie (flotte, budget, fréquences).

Une journée :
0. Événements du jour : début ou fin des pluies, pannes, nouveau quartier, pic de signalements.
1. Mairie, ouverture : pannes aléatoires, maintenance préventive, points hors service.
2. Ménages : production (taille, niveau socio-économique, saison, fêtes), abonnement (prix, régularité
   observée, distance, voisinage), choix d'évacuation : pré-collecte (abonnés ; dépôt sauvage si le retard
   dépasse la tolérance), apport volontaire au point ou dépôt sauvage (non-abonnés ; plus probable loin du
   point, sans surveillance, près d'un dépotoir laissé au-delà du délai critique).
3. Pré-collecteurs : point habituel plein ou fermé → points voisins (détour, capacité perdue) ; plus de
   place → une part déversée, le reste attend.
4. Brigade Laabal : signalements (citoyens, agents, capteurs) avec fausses alertes, pièges et doublons ;
   filtres automatiques ; vérification sur place par priorité (gravité, volume, lieux sensibles, fiabilité)
   AVANT toute mobilisation de camion ; nettoyage manuel des petits dépotoirs validés.
5. Mairie, collecte : tournées du plan ; panne → réserve, location, puis réaffectation aux camions qui ont
   de la place ; capacité libre → points en alerte et dépotoirs validés (priorité sanitaire), dans la
   limite du budget (mode économie au-delà du seuil d'alerte).
6. Bilan : coûts par poste, budget, indicateurs.

Les hypothèses chiffrées viennent de params/base.yaml (provisoires). Le modèle compare des scénarios À
ÉVÉNEMENTS IDENTIQUES (même graine) ; il ne prédit pas l'avenir au m³ près.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache

import mesa
import numpy as np

from app.domain import Saison
from app.params.models import EvenementSim, Parametres
from app.sim.depotoirs import DETECTE, DISPARU, EN_EVACUATION, RESORBE, SIGNALE, VERIFIE, Depotoirs, decaler

FENETRE_QUALITE = 7  # jours de mémoire des débordements pour la satisfaction des abonnés
DISTANCE_CONFORT_KM = 0.5  # en deçà, la distance au point ne décourage pas l'abonnement
QUALITE_SANS_POINT = 0.6  # satisfaction quand aucun point n'est accessible
PLAFOND_DEPOTOIR = 3.0  # un dépotoir grossit jusqu'à 3 × le volume moyen, puis un autre apparaît à côté
NOUVEAU_SITE_JOUR = 0.05  # chance qu'un dépôt du jour ouvre un nouveau site plutôt que grossir l'ancien
PART_SIGNALEE_INITIALE = 0.2
PART_VERIFIEE_INITIALE = 0.1
DECROISSANCE_SURVEILLANCE = 0.98
SITES_PAR_VOISINAGE = 24
POSTES = ("equipes", "carburant", "traitement", "reparation", "brigade", "location", "subvention")


@dataclass(frozen=True)
class Leviers:
    """Décisions de crise testées par l'arbitrage (IA 8.5). Valeurs nulles = plan seul."""

    renfort_laabal: float = 0.0  # part de la capacité de nettoyage envoyée soulager les points saturés
    camions_location: int = 0  # camions loués : réserve en cas de panne, sinon capacité libre
    subvention_fcfa: float = 0.0  # baisse du prix mensuel de l'abonnement, payée par la mairie
    voyages_location: int = 3  # voyages par jour d'un camion loué (hypothèse)


@dataclass
class Journee:
    """Flux et états d'un jour (volumes en m³, masses en t, coûts en FCFA)."""

    genere_t: float = 0.0
    precollecte_t: float = 0.0  # livré aux points par les pré-collecteurs
    apport_volontaire_t: float = 0.0  # apporté au point par les non-abonnés
    collecte_t: float = 0.0  # enlevé par les camions (points + dépotoirs)
    collecte_depotoirs_t: float = 0.0
    sauvage_ajoute_t: float = 0.0
    laabal_t: float = 0.0
    resorption_informelle_t: float = 0.0
    caniveaux_t: float = 0.0
    autres_filieres_t: float = 0.0
    variation_attente_t: float = 0.0  # déchets d'abonnés en attente de pré-collecte (variation du jour)
    km: float = 0.0
    camions_en_panne: int = 0
    tournees_non_assurees: int = 0
    collectes_reportees: int = 0
    passages_supplementaires: int = 0
    signalements: int = 0
    fausses_alertes_ecartees: int = 0
    pieges_detectes: int = 0
    doublons_filtres: int = 0
    verifications: int = 0
    deplacements_evites: int = 0
    depotoirs_resorbes: int = 0
    volume_resorbe_m3: float = 0.0
    reoptimisations: int = 0
    affectations: dict[str, str] = field(default_factory=dict)
    couts: dict[str, float] = field(default_factory=lambda: dict.fromkeys(POSTES, 0.0))

    @property
    def cout_fcfa(self) -> float:
        return float(sum(self.couts.values()))

    @property
    def cout_leviers_fcfa(self) -> float:
        return float(self.couts["location"] + self.couts["subvention"])


# ---------------------------------------------------------------------------------------------- lieux sensibles

def _aux_points(valeurs: np.ndarray, indices: np.ndarray, defaut: float | bool = 0.0) -> np.ndarray:
    """valeurs[indices], ou `defaut` partout si le plan n'a aucun point de regroupement."""
    return valeurs[indices] if len(valeurs) else np.full(len(indices), defaut, dtype=np.asarray(defaut).dtype)


@lru_cache(maxsize=1)
def _lieux_sensibles() -> tuple[np.ndarray, np.ndarray] | None:
    """Écoles, marchés, centres de santé de l'instantané OSM (data/snapshots/lieux_*.geojson)."""
    from app import config

    fichiers = sorted(config.SNAPSHOTS_DIR.glob("lieux_*.geojson"))
    if not fichiers:
        return None
    lieux = json.loads(fichiers[-1].read_text(encoding="utf-8"))["features"]
    pts = [f["geometry"]["coordinates"] for f in lieux if (f.get("geometry") or {}).get("type") == "Point"
           and f["properties"].get("amenity") in {"school", "marketplace", "hospital", "clinic", "doctors"}]
    if not pts:
        return None
    a = np.array(pts, dtype=float)
    return a[:, 0], a[:, 1]


class Sensibilite:
    """Un dépotoir proche d'une école, d'un marché ou d'un centre de santé (OSM) est prioritaire."""

    def __init__(self, params: Parametres, rng: np.random.Generator) -> None:
        self.rayon = params.simulation.signalements.rayon_sensible_m
        self.part = params.simulation.signalements.part_sensible_sans_osm
        self.rng = rng
        lieux = _lieux_sensibles()
        self.arbre = None
        if lieux is not None:
            from scipy.spatial import cKDTree

            self.kx = 111_320.0 * math.cos(math.radians(float(np.mean(lieux[1]))))
            self.arbre = cKDTree(np.column_stack([lieux[0] * self.kx, lieux[1] * 111_320.0]))
        self.source = "OSM" if self.arbre is not None else "hypothèse"

    def __call__(self, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
        if self.arbre is None:
            return self.rng.random(len(lon)) < self.part
        d, _ = self.arbre.query(np.column_stack([lon * self.kx, lat * 111_320.0]), k=1)
        return d <= self.rayon


# ---------------------------------------------------------------------------------------------- agents

class PointRegroupement(mesa.Agent):
    """Point de regroupement : son état vit dans les tableaux du modèle (stock, capacité…), indice k."""

    def __init__(self, model: ModeleOuaga, k: int, id_: str, zone: str, lon: float, lat: float,
                 dans_plan: bool = True) -> None:
        super().__init__(model)
        self.k, self.id_, self.zone, self.lon, self.lat, self.dans_plan = k, id_, zone, lon, lat, dans_plan

    @property
    def stock(self) -> float:
        return float(self.model.p_stock[self.k])

    @property
    def capacite(self) -> float:
        return float(self.model.p_cap[self.k])

    @property
    def remplissage(self) -> float:
        return self.stock / self.capacite if self.capacite else 0.0

    @property
    def sature(self) -> bool:
        return self.stock >= 0.95 * self.capacite

    @property
    def visite(self) -> bool:
        return bool(self.model.p_visite[self.k])

    def accessible_camion(self) -> bool:
        m = self.model
        return not m.p_hs[self.k] and not (m.p_inondable[self.k] and m.p_pluie[self.k])

    def vider(self, volume_max: float) -> float:
        m = self.model
        pris = min(float(m.p_stock[self.k]), volume_max)
        m.p_stock[self.k] -= pris
        m.p_visite[self.k] = True
        return pris


class Menages(mesa.Agent):
    """Ménages agrégés par voisinage (un groupe par point de regroupement, plus les secteurs sans point)."""

    def step(self) -> None:
        m, p = self.model, self.model.params
        a, s = p.abonnement, p.simulation.menages
        g = m.g
        pt = g["point"]
        a_point = pt >= 0
        pts = np.where(a_point, pt, 0)

        # Abonnement : prix, distance, régularité observée (débordements, retards), incitation du voisinage.
        prix_effectif = max(0.0, a.prix_mensuel_fcfa - m.leviers.subvention_fcfa)
        prix = math.exp(-a.sensibilite_prix * (prix_effectif - a.prix_reference_fcfa) / 1000)
        distance = np.exp(-a.sensibilite_distance * np.maximum(0.0, g["distance_km"] - DISTANCE_CONFORT_KM))
        tolere = max(s.retard_tolere_jours, 0.5)
        retard = np.divide(g["attente"], g["demande"], out=np.zeros_like(g["attente"]), where=g["demande"] > 1e-9)
        irregularite = 0.5 * _aux_points(m.taux_debordement(), pts) + 0.5 * np.minimum(retard / (2 * tolere), 1.0)
        individuel = np.where(a_point, a.taux_initial * prix * distance * (1 - s.poids_regularite * irregularite),
                              a.taux_initial * prix * QUALITE_SANS_POINT)
        zi = g["zone"]
        nz = len(m.zones)
        pop_zone = np.bincount(zi, weights=g["population"], minlength=nz)
        voisinage = np.bincount(zi, weights=g["population"] * g["abonnement"], minlength=nz) / np.maximum(pop_zone, 1e-9)
        w = s.incitation_communautaire
        desire = np.minimum(0.95, (1 - w) * individuel + w * voisinage[zi])
        g["abonnement"] = np.clip(g["abonnement"] + a.vitesse_adoption * (desire - g["abonnement"]), 0.0, 0.95)

        # Production.
        production = g["population"] * p.dechets.production_kg_hab_jour * m.facteur_socio[zi] / p.dechets.densite_kg_m3
        if m.pluie:
            production = production * np.where(m.pluie_zone[zi], p.dechets.facteur_saison_pluies, 1.0)
        if m.festif:
            production = production * s.facteur_festif
        m.jour.genere_t += m.t(production.sum())
        sauvage = np.zeros_like(production)

        # Abonnés : remise au pré-collecteur ; au-delà du retard toléré, une part part en dépôt sauvage.
        g["demande"] = production * g["abonnement"]
        g["attente"] += g["demande"]
        variation = g["demande"].sum()
        retard = np.divide(g["attente"], g["demande"], out=np.zeros_like(g["attente"]), where=g["demande"] > 1e-9)
        jete = np.where(retard > s.retard_tolere_jours, g["attente"] * s.part_sauvage_en_retard, 0.0)
        g["attente"] -= jete
        variation -= jete.sum()
        sauvage += jete
        m.jour.variation_attente_t += m.t(variation)

        # Non-abonnés : apport volontaire si le point est proche, ouvert et pas en alerte.
        reste = production - g["demande"]
        stock, cap = _aux_points(m.p_stock, pts), _aux_points(m.p_cap, pts)
        ouvert = a_point & ~_aux_points(m.p_hs, pts, True) & (stock < p.simulation.points.seuil_alerte * cap)
        part = np.where(ouvert, s.apport_volontaire_max * np.exp(-g["distance_km"] / s.distance_apport_km), 0.0)
        apporte = reste * part
        place = np.maximum(cap - stock, 0.0)
        pris = np.where(ouvert, np.minimum(apporte, place), 0.0)
        np.add.at(m.p_stock, pts[ouvert], pris[ouvert])
        m.p_deborde[pts[ouvert & (apporte > pris + 1e-9)]] = True
        m.jour.apport_volontaire_t += m.t(pris.sum())
        sauvage += apporte - pris
        reste -= apporte

        # Dépôt sauvage : plus probable loin du point, sans surveillance, près d'un dépotoir laissé à l'abandon.
        d = np.where(a_point, g["distance_km"], 2.0)
        facteur_distance = 0.7 + 0.6 * (1 - np.exp(-d))
        surveillance = 1 - s.effet_surveillance * m.surveillance[zi]
        probabilite = np.minimum(1.0, a.propension_depot_sauvage * facteur_distance * surveillance * m.attraction())
        jete = reste * probabilite
        sauvage += jete
        m.jour.autres_filieres_t += m.t((reste - jete).sum())
        m.deposer_sauvage(sauvage)


class PreCollecteurs(mesa.Agent):
    """Équipes de pré-collecte, par zone (charrettes, tricycles, camionnettes)."""

    def __init__(self, model: ModeleOuaga) -> None:
        super().__init__(model)
        v = model.params.simulation.precollecte.vehicules
        total = sum(x.part for x in v) or 1.0
        self.capacite_equipe_m3 = sum(x.part / total * x.capacite_m3 * x.rotations_jour for x in v)

    def step(self) -> None:
        m, p = self.model, self.model.params
        s = p.simulation.precollecte
        g = m.g
        zi = g["zone"]
        nz = len(m.zones)
        demande = np.bincount(zi, weights=g["attente"], minlength=nz)
        equipement = np.ones(nz)
        np.minimum.at(equipement, zi, g["equipement"])
        capacite = m.equipes * self.capacite_equipe_m3 * equipement
        ratio = np.divide(np.minimum(capacite, demande), demande, out=np.zeros(nz), where=demande > 0)
        pris = g["attente"] * ratio[zi]
        g["attente"] -= pris
        variation = -pris.sum()

        pt = g["point"]
        sans_point = pt < 0
        sauvage = np.where(sans_point, pris, 0.0)  # aucun point : la charrette décharge… dans la nature
        a_livrer = np.where(sans_point, 0.0, pris)
        pts = np.where(sans_point, 0, pt)
        ouvert = ~sans_point & ~_aux_points(m.p_hs, pts, True)
        place = np.maximum(_aux_points(m.p_cap, pts) - _aux_points(m.p_stock, pts), 0.0)
        livre = np.where(ouvert, np.minimum(a_livrer, place), 0.0)
        np.add.at(m.p_stock, pts[ouvert], livre[ouvert])
        reste = a_livrer - livre
        m.p_deborde[pts[ouvert & (reste > 1e-9)]] = True
        # Point plein ou fermé : points voisins, chaque détour coûte une part de la capacité (elle revient demain).
        for i in np.flatnonzero(reste > 1e-9):
            for k, v in enumerate(m.p_voisins[pts[i]][: s.detour_max_points], start=1):
                if v < 0 or reste[i] <= 1e-9:
                    break
                if m.p_hs[v]:
                    continue
                tente = reste[i] * (1 - s.perte_detour) ** k
                prend = min(tente, max(m.p_cap[v] - m.p_stock[v], 0.0))
                m.p_stock[v] += prend
                livre[i] += prend
                reste[i] -= prend
        m.jour.precollecte_t += m.t(livre.sum())
        deverse = reste * s.deversement_saturation  # plus de place : une part déversée, le reste attend
        sauvage += deverse
        g["attente"] += reste - deverse
        variation += (reste - deverse).sum()
        m.jour.variation_attente_t += m.t(variation)
        m.deposer_sauvage(sauvage)

        # Rentabilité : sous le seuil d'abonnés par équipe, des équipes arrêtent ; au-dessus, d'autres arrivent.
        menages = np.bincount(zi, weights=g["population"] * g["abonnement"], minlength=nz) / p.population.taille_menage
        par_equipe = np.divide(menages, m.equipes, out=np.zeros(nz), where=m.equipes > 0)
        seuil = p.precollecte.seuil_rentabilite_abonnes
        m.equipes = np.where(par_equipe < seuil, m.equipes * 0.99,
                             np.where(par_equipe > 1.5 * seuil, m.equipes * 1.005, m.equipes))


@dataclass
class TourneeCycle:
    points: list[str]
    capacite_t: float
    cout_fcfa: float
    km: float


class Camion(mesa.Agent):
    def __init__(self, model: ModeleOuaga, id_: str, type_: str, capacite_t: float, cout_km: float, cout_jour: float,
                 tournees: dict[int, TourneeCycle], decalage: int) -> None:
        super().__init__(model)
        self.id_, self.type_, self.capacite_t, self.cout_km, self.cout_jour = id_, type_, capacite_t, cout_km, cout_jour
        self.tournees, self.decalage = tournees, decalage
        self.panne_jours = 0
        self.maintenance = False
        self.libre_t = 0.0  # capacité restante aujourd'hui
        self.engage = False  # sorti aujourd'hui (coût fixe de l'équipe compté)

    @property
    def disponible(self) -> bool:
        return self.panne_jours == 0 and not self.maintenance

    def sortir(self) -> None:
        m = self.model
        if not self.engage:
            self.engage = True
            self.libre_t = m.params.simulation.mairie.voyages_max_jour * self.capacite_t * m.facteur_capacite
            m.jour.couts["equipes"] += self.cout_jour

    def executer(self, tournee: TourneeCycle) -> list[str]:
        """Suit la tournée du plan ; renvoie les points non vidés (capacité épuisée)."""
        m = self.model
        self.sortir()
        reste_m3 = min(tournee.capacite_t * m.facteur_capacite, self.libre_t) * 1000 / m.params.dechets.densite_kg_m3
        oublies = []
        pris_m3 = 0.0
        stock, hs, inondable = m.p_stock, m.p_hs, m.p_inondable
        for pid in tournee.points:
            k = m.indice_point.get(pid)
            if k is None:
                continue
            if hs[k] or (inondable[k] and m.p_pluie[k]):
                m.jour.collectes_reportees += 1  # inondé ou hors service : collecte reportée
                continue
            if reste_m3 <= 1e-9:
                oublies.append(pid)
                continue
            pris = min(float(stock[k]), reste_m3)
            stock[k] -= pris
            if stock[k] > 1e-9:
                oublies.append(pid)
            m.p_visite[k] = True
            reste_m3 -= pris
            pris_m3 += pris
        self.collecter(m.t(pris_m3))
        km = tournee.km / m.facteur_capacite
        m.jour.km += km
        m.jour.couts["carburant"] += km * self.cout_km
        return oublies

    def collecter(self, tonnes: float) -> None:
        m = self.model
        self.libre_t -= tonnes
        m.jour.collecte_t += tonnes
        m.jour.couts["traitement"] += tonnes * m.params.simulation.mairie.cout_traitement_t_fcfa


class Mairie(mesa.Agent):
    """Flotte (pannes, maintenance, réaffectation), fréquences dynamiques, budget."""

    def ouvrir_journee(self) -> None:
        m = self.model
        s = m.params.simulation
        taux = m.params.flotte.taux_panne_journalier
        mini, maxi = s.mairie.duree_panne_jours
        nouvelles = 0
        for c in m.camions:
            c.engage, c.libre_t = False, 0.0
            if c.panne_jours == 0 and m.random.random() < taux:
                c.panne_jours = m.random.randint(mini, max(mini, maxi))
                m.jour.couts["reparation"] += s.mairie.cout_reparation_fcfa
                nouvelles += 1
            n = s.mairie.maintenance_preventive_jours
            c.maintenance = bool(n) and (m.jour_courant + c.decalage) % n == 0
        if nouvelles:  # une panne isolée est courante : réaffectée, comptée, mais notée au journal dès 2 camions
            m.declencher("panne", f"{nouvelles} camions en panne le même jour : tournées réaffectées",
                         noter=nouvelles >= 2)
        m.p_hs[:] = m.rng.random(len(m.p_hs)) < s.points.taux_hors_service_jour
        m.jour.camions_en_panne = sum(c.panne_jours > 0 for c in m.camions)

    def faire_les_tournees(self) -> None:
        m = self.model
        jour_cycle = m.jour_courant % m.n_jours
        prevues = [(c, c.tournees[jour_cycle]) for c in m.camions if jour_cycle in c.tournees]
        if m.facteur_capacite <= 0:
            m.jour.tournees_non_assurees += len(prevues)
            return
        reserve = [c for c in m.camions if c.disponible and jour_cycle not in c.tournees]
        loues = [m.camion_loue(k) for k in range(m.leviers.camions_location)]
        orphelins: list[str] = []
        for camion, tournee in prevues:
            if camion.disponible:
                executant = camion
            elif reserve:  # un camion de réserve reprend la tournée du camion en panne
                executant = reserve.pop()
            elif loues:  # sinon un camion loué la reprend
                executant = loues.pop()
            else:
                orphelins.extend(tournee.points)
                m.jour.tournees_non_assurees += 1
                continue
            m.jour.affectations[camion.id_] = executant.id_
            orphelins.extend(executant.executer(tournee))

        # Réaffectation et passages en plus : camions déjà sortis d'abord (pas de nouvelle équipe à payer),
        # puis la réserve et les camions loués.
        flotte = sorted([c for c in m.camions if c.disponible] + loues, key=lambda c: not c.engage)
        voyages = m.params.simulation.mairie.voyages_max_jour
        libre_t = sum(c.libre_t if c.engage else voyages * c.capacite_t * m.facteur_capacite for c in flotte)
        taches = self._taches(orphelins, libre_t * 1000 / m.params.dechets.densite_kg_m3)
        for camion in flotte:
            if not taches:
                break
            camion.sortir()
            while taches and camion.libre_t > 0.2:
                _, genre, cle = taches[0]
                pris = self._servir(camion, genre, cle)
                # Point vidé (ou rien à prendre) : tâche terminée. Dépotoir : terminé s'il est résorbé,
                # sinon le camion est plein et le suivant continue.
                if pris is None or pris <= 0 or (
                    m.points[cle].stock <= 1e-9 if genre == "point" else m.depotoirs.statut[int(cle)] in (RESORBE, DISPARU)
                ):
                    taches.pop(0)

    def _taches(self, orphelins: list[str], libre_m3: float) -> list[tuple[float, str, object]]:
        """Liste priorisée : points orphelins, urgences (points pleins, dépotoirs sensibles ou en retard),
        points en alerte, autres dépotoirs validés. Mode économie : urgences seulement."""
        m = self.model
        s = m.params.simulation
        economie = m.mode_economie
        taches: list[tuple[float, str, object]] = []
        for pid in dict.fromkeys(orphelins):
            p = m.points.get(pid)
            if p is not None and p.accessible_camion() and p.stock > 0:
                taches.append((0 - p.remplissage, "point", pid))
        if not s.mairie.frequence_dynamique:
            return sorted(taches)
        remplissage = np.divide(m.p_stock, m.p_cap, out=np.zeros_like(m.p_stock), where=m.p_cap > 0)
        accessible = ~m.p_hs & ~(m.p_inondable & m.p_pluie) & ~m.p_visite
        seuil = 0.95 if economie else s.points.seuil_alerte
        deja = set(orphelins)
        for k in np.flatnonzero(accessible & (remplissage >= seuil)):
            pid = m.ids_points[k]
            if pid not in deja:
                taches.append(((1 if remplissage[k] >= 0.95 else 2) - float(remplissage[k]), "point", pid))
        d = m.depotoirs
        statut = d.vue("statut")
        valides = np.flatnonzero(((statut == VERIFIE) | (statut == EN_EVACUATION)) & d.vue("camion"))
        if len(valides):
            prio = d.priorite(m.jour_courant, s.brigade.delai_critique_jours, valides)
            prio = prio / (prio.max() or 1.0)
            urgent = d.sensible[valides] | (m.jour_courant - d.verifie[valides] > s.brigade.delai_critique_jours)
            cle = np.where(urgent, 1 - prio, 3 - prio)
            if economie:
                valides, cle = valides[urgent], cle[urgent]
            ordre = np.argsort(cle, kind="stable")
            # Inutile de trier plus de dépotoirs que la capacité libre du jour ne peut en prendre.
            n = int(np.searchsorted(np.cumsum(d.volume[valides[ordre]]), 1.2 * libre_m3)) + 1
            taches.extend((float(cle[k]), "depotoir", int(valides[k])) for k in ordre[:n])
        return sorted(taches)

    def _servir(self, camion: Camion, genre: str, cle: object) -> float | None:
        """Un passage hors tournée (voyage aller-retour) ; renvoie les tonnes prises ou None si rien à faire."""
        m = self.model
        s = m.params.simulation.mairie
        cap_m3 = min(camion.libre_t, camion.capacite_t * m.facteur_capacite) * 1000 / m.params.dechets.densite_kg_m3
        if genre == "point":
            p = m.points[cle]
            if p.stock <= 1e-9 or not p.accessible_camion():
                return None
            pris = p.vider(cap_m3)
        else:
            i = int(cle)
            if m.depotoirs.statut[i] in (RESORBE, DISPARU):
                return None
            pris = m.depotoirs.enlever(i, cap_m3, m.jour_courant)
            m.jour.collecte_depotoirs_t += m.t(pris)
            m.jour.volume_resorbe_m3 += pris
            if m.depotoirs.statut[i] == RESORBE:
                m.jour.depotoirs_resorbes += 1
        tonnes = m.t(pris)
        camion.collecter(tonnes)
        km = s.distance_voyage_km * max(tonnes / max(camion.capacite_t, 1e-9), 0.3) / m.facteur_capacite
        m.jour.km += km
        m.jour.couts["carburant"] += km * camion.cout_km
        m.jour.passages_supplementaires += 1
        return tonnes

    def cloturer_budget(self) -> None:
        m = self.model
        m.depenses_cumulees += m.jour.cout_fcfa
        prorata = m.params.budget.mensuel_fcfa / 30 * (m.jour_courant + 1)
        economie = prorata > 0 and m.depenses_cumulees > m.params.simulation.mairie.seuil_alerte_budget * prorata
        if economie != m.mode_economie:
            m.noter("budget", "Seuil d'alerte budgétaire atteint : passages en plus limités aux urgences" if economie
                    else "Dépenses revenues sous le seuil d'alerte : fréquences normales")
        m.mode_economie = economie


class Laabal(mesa.Agent):
    """Signalements, vérification sur place, nettoyage manuel des petits dépotoirs validés."""

    def step(self) -> None:
        m = self.model
        s = m.params.simulation
        d = m.depotoirs
        n = d.n

        # 1. Disparition hors Laabal (brûlage, récupération, ruissellement) ; pluie : une part part aux caniveaux.
        if n:
            actifs = d.actifs()
            vol = d.vue("volume")
            disparu = vol * s.resorption_informelle_jour * actifs
            caniveaux = (vol * s.pluies.ruissellement_jour * actifs * m.pluie_zone[d.vue("zone")]
                         if m.pluie else np.zeros(n))
            vol -= disparu + caniveaux
            m.jour.resorption_informelle_t += m.t(float(disparu.sum()))
            m.jour.caniveaux_t += m.t(float(caniveaux.sum()))
            fini = actifs & (vol <= 0.05)
            m.jour.resorption_informelle_t += m.t(float(vol[fini].sum()))
            vol[fini] = 0.0
            d.vue("statut")[fini] = DISPARU

        # 2. Nouveaux signalements, fausses alertes, pièges, doublons ; filtres automatiques.
        sig = s.signalements
        reels = 0
        if n:
            non_signales = np.flatnonzero(d.vue("statut") == DETECTE)
            tires = non_signales[m.rng.random(len(non_signales)) < min(1.0, sig.probabilite_jour * m.facteur_pic)]
            d.statut[tires] = SIGNALE
            d.signale[tires] = m.jour_courant
            d.fiabilite[tires] = m.tirer_fiabilite(len(tires))
            reels = len(tires)
        fausses = int(m.rng.poisson(reels * sig.taux_fausses_alertes * m.facteur_pic)) if reels else 0
        pieges = int(m.rng.poisson(reels * sig.taux_pieges)) if reels else 0
        doublons = int(m.rng.poisson(reels * sig.taux_doublons)) if reels else 0
        doublons_filtres = int(m.rng.binomial(doublons, sig.detection_doublons)) if doublons else 0
        rejetees = int(m.rng.binomial(fausses, sig.rejet_coordonnees)) if fausses else 0
        m.file_fantomes += np.array([pieges, fausses - rejetees, doublons - doublons_filtres])
        m.jour.signalements += reels + fausses + pieges + doublons
        m.jour.doublons_filtres += doublons_filtres
        m.jour.fausses_alertes_ecartees += rejetees

        # 3. Vérification sur place, avant toute mobilisation de camion.
        capacite = int(m.params.laabal.effectif * s.brigade.part_verification * s.brigade.verifications_agent_jour)
        en_file = np.flatnonzero(d.vue("statut") == SIGNALE)
        fantomes = int(m.file_fantomes.sum())
        total = len(en_file) + fantomes
        if capacite and total:
            # Un faux signalement ne se distingue qu'une fois sur place : visites au prorata de la file.
            visites = min(fantomes, round(capacite * fantomes / total))
            if visites:
                vus = m.rng.multivariate_hypergeometric(m.file_fantomes, visites)
                m.file_fantomes -= vus
                m.jour.pieges_detectes += int(vus[0])
                m.jour.fausses_alertes_ecartees += int(vus[1])
                m.jour.doublons_filtres += int(vus[2])
                if vus[0]:  # piège : zone marquée à risque (surveillance renforcée)
                    zones = m.rng.integers(len(m.zones), size=int(vus[0]))
                    np.add.at(m.surveillance, zones, 0.1)
            m.jour.deplacements_evites += visites  # autant d'équipages lourds non mobilisés pour rien
            reste = capacite - visites
            verifies = 0
            if reste > 0 and len(en_file):
                prio = d.priorite(m.jour_courant, s.brigade.delai_critique_jours, en_file) * d.fiabilite[en_file]
                choisis = en_file[np.argsort(-prio)[:reste]]
                verifies = len(choisis)
                d.statut[choisis] = VERIFIE
                d.verifie[choisis] = m.jour_courant
                d.volume_valide[choisis] = d.volume[choisis]
                erreur = m.rng.normal(0, s.brigade.erreur_estimation_volume, verifies)
                d.volume_estime[choisis] = np.maximum(d.volume[choisis] * (1 + erreur), 0.1)
                d.camion[choisis] = d.volume_estime[choisis] > s.brigade.seuil_camion_m3
                np.add.at(m.surveillance, d.zone[choisis], 0.01)
                if (d.sensible[choisis] & d.camion[choisis]).any():
                    m.declencher("depotoir_prioritaire", "Dépotoir validé près d'un lieu sensible : intégré aux passages")
            m.jour.verifications += visites + verifies
            m.jour.couts["brigade"] += (visites + verifies) * s.brigade.cout_verification_fcfa
            np.minimum(m.surveillance, 1.0, out=m.surveillance)

        # 4. Nettoyage manuel : petits dépotoirs validés ; renfort éventuel vers les points saturés (levier).
        nettoyage = m.params.laabal.effectif * (1 - s.brigade.part_verification) * m.params.laabal.capacite_m3_agent_jour
        renfort = nettoyage * m.leviers.renfort_laabal
        nettoyage -= renfort
        if renfort > 0:
            for k in np.argsort(-(m.p_stock / np.maximum(m.p_cap, 1e-9))):
                if renfort <= 0 or m.p_stock[k] < 0.8 * m.p_cap[k]:
                    break
                pris = min(renfort, m.p_stock[k] - 0.5 * m.p_cap[k])
                m.p_stock[k] -= pris
                renfort -= pris
                m.jour.laabal_t += m.t(pris)
                m.jour.couts["brigade"] += pris * s.brigade.cout_m3_nettoye_fcfa
        nettoyage += renfort
        statut = d.vue("statut")
        petits = np.flatnonzero(((statut == VERIFIE) | (statut == EN_EVACUATION)) & ~d.vue("camion"))
        if len(petits) and nettoyage > 0:
            ordre = petits[np.argsort(-d.priorite(m.jour_courant, s.brigade.delai_critique_jours, petits))]
            pris, resorbes = d.enlever_lot(ordre, nettoyage, m.jour_courant)
            m.jour.laabal_t += m.t(pris)
            m.jour.volume_resorbe_m3 += pris
            m.jour.couts["brigade"] += pris * s.brigade.cout_m3_nettoye_fcfa
            m.jour.depotoirs_resorbes += resorbes
        m.surveillance *= DECROISSANCE_SURVEILLANCE


# ---------------------------------------------------------------------------------------------- modèle

class ModeleOuaga(mesa.Model):
    def __init__(self, params: Parametres, plan: dict, graine: int, leviers: Leviers | None = None,
                 journaliser: bool = False) -> None:
        super().__init__(rng=graine)
        self.params = params
        self.plan = plan
        self.leviers = leviers or Leviers()
        self.rng = np.random.default_rng(graine)
        self.journaliser = journaliser
        self.journal: list[dict] = []
        self.n_jours = max(1, len(plan.get("jours", [])))
        self.jour_courant = 0
        self.jour = Journee()
        s = params.simulation
        self.zones: list[str] = []
        self._indices: dict[str, int] = {}
        self.depotoirs = Depotoirs()
        self.sensibilite = Sensibilite(params, self.rng)
        self.depenses_cumulees = 0.0
        self.mode_economie = False
        self.file_fantomes = np.zeros(3, dtype=np.int64)  # pièges, fausses alertes, doublons en attente de visite
        self.pluie = self.festif = False
        self.facteur_pic = self.facteur_capacite = 1.0
        self.plan_pluvieux = plan.get("saison") == Saison.PLUIES.value
        self.quartiers: list[dict] = []
        self.ouvertures: list[tuple[int, int, str]] = []
        self.declencheurs: set[str] = set()
        self.declencheurs_veille: set[str] = set()
        self.jours_pluie: dict[int, list[tuple[str | None, float | None]]] = {}  # jour → (secteur, vitesse)
        self.pluie_zone = np.zeros(0, dtype=bool)
        self.p_pluie = np.zeros(0, dtype=bool)
        self.p_zone = np.zeros(0, dtype=np.int64)
        self.jours_pic: dict[int, float] = {}

        # Points de regroupement : état en tableaux.
        self.points: dict[str, PointRegroupement] = {}
        self.ids_points: list[str] = []
        self.indice_point: dict[str, int] = {}
        self.p_stock = np.zeros(0)
        self.p_cap = np.zeros(0)
        self.p_hs = np.zeros(0, dtype=bool)
        self.p_inondable = np.zeros(0, dtype=bool)
        self.p_visite = np.zeros(0, dtype=bool)
        self.p_deborde = np.zeros(0, dtype=bool)
        self.p_historique = np.zeros((0, FENETRE_QUALITE), dtype=bool)
        self.p_voisins = np.zeros((0, max(s.precollecte.detour_max_points, 1)), dtype=np.int64)
        for p in plan["points"]:
            self._ajouter_point(p["id"], p.get("zone", "?"), p.get("lon", 0.0), p.get("lat", 0.0),
                                params.points_regroupement.capacite_m3)
        self._relier_voisins()
        self.p_inondable = self.rng.random(len(self.p_cap)) < s.pluies.part_points_inaccessibles

        # Ménages agrégés : un groupe par point, plus les secteurs sans point (besoins non servis du plan).
        lignes = [(p.get("zone", "?"), p["population"], self.ids_points.index(p["id"]), p.get("distance_moy_m", 500) / 1000,
                   p.get("lon", 0.0), p.get("lat", 0.0), 1.0) for p in plan["points"]]
        lignes += [(n.get("zone", "?"), n["population"], -1, np.nan, n.get("lon", 0.0), n.get("lat", 0.0), 1.0)
                   for n in plan.get("non_servis", []) if n.get("type") == "mailles" and n.get("population")]
        self.g: dict[str, np.ndarray] = {
            "zone": np.array([self.indice_zone(z) for z, *_ in lignes], dtype=np.int64),
            "population": np.array([x[1] for x in lignes], dtype=float),
            "point": np.array([x[2] for x in lignes], dtype=np.int64),
            "distance_km": np.nan_to_num(np.array([x[3] for x in lignes], dtype=float), nan=2.0),
            "lon": np.array([x[4] for x in lignes], dtype=float),
            "lat": np.array([x[5] for x in lignes], dtype=float),
            "equipement": np.array([x[6] for x in lignes], dtype=float),
        }
        k = len(lignes)
        self.g["abonnement"] = np.full(k, params.abonnement.taux_initial)
        self.g["attente"] = np.zeros(k)
        self.g["demande"] = np.zeros(k)
        self.g["depotoir"] = np.full(k, -1, dtype=np.int64)
        self.sites_lon = self.sites_lat = np.zeros((0, SITES_PAR_VOISINAGE))
        self.sites_sensible = np.zeros((0, SITES_PAR_VOISINAGE), dtype=bool)
        self._ajouter_sites(np.arange(k))

        nz = len(self.zones)
        pop_zone = np.bincount(self.g["zone"], weights=self.g["population"], minlength=nz)
        # Quartiers aisés ou modestes : la production varie d'une zone à l'autre, la moyenne de la ville reste
        # celle des paramètres.
        socio = 1 + s.menages.ecart_socio_economique * self.rng.uniform(-1, 1, nz)
        self.facteur_socio = socio / (float((socio * pop_zone).sum()) / max(float(pop_zone.sum()), 1.0))
        self.surveillance = np.zeros(nz)
        self.equipes = params.precollecte.nb_precollecteurs * pop_zone / max(pop_zone.sum(), 1.0)
        self.menages = Menages(self)
        self.precollecteurs = PreCollecteurs(self)
        self._semer_depotoirs(s.stock_sauvage_initial_m3)

        tournees: dict[str, dict[int, TourneeCycle]] = {}
        for j in plan.get("jours", []):
            for t in j["tournees"]:
                tournees.setdefault(t["camion"], {})[j["jour"]] = TourneeCycle(
                    [a["nom"] for a in t["arrets"] if a["type"] == "point"],
                    t["voyages"] * t["capacite_t"], t["cout_fcfa"], t["km"])
        self.camions: list[Camion] = []
        for ty in params.flotte.types:
            for i in range(ty.disponibles):
                cid = f"{ty.type}-{i + 1:02d}"
                self.camions.append(Camion(self, cid, ty.type, ty.capacite_t, ty.cout_km_fcfa, ty.cout_jour_fcfa,
                                           tournees.get(cid, {}), len(self.camions)))
        self.mairie = Mairie(self)
        self.laabal = Laabal(self)
        self.evenements: dict[int, list[EvenementSim]] = {}
        for ev in s.evenements:
            self.evenements.setdefault(ev.jour, []).append(ev)

    # ------------------------------------------------------------------ construction

    def indice_zone(self, zone: str) -> int:
        if zone not in self._indices:
            self._indices[zone] = len(self.zones)
            self.zones.append(zone)
            if hasattr(self, "surveillance"):  # zone créée en cours de simulation (nouveau quartier)
                ecart = self.params.simulation.menages.ecart_socio_economique
                self.facteur_socio = np.append(self.facteur_socio, 1 + ecart * self.rng.uniform(-1, 1))
                self.surveillance = np.append(self.surveillance, 0.0)
                self.equipes = np.append(self.equipes, 0.0)
        return self._indices[zone]

    def _ajouter_point(self, id_: str, zone: str, lon: float, lat: float, capacite: float, dans_plan: bool = True) -> int:
        k = len(self.ids_points)
        self.ids_points.append(id_)
        self.indice_point[id_] = k
        self.points[id_] = PointRegroupement(self, k, id_, zone, lon, lat, dans_plan)
        self.p_zone = np.append(self.p_zone, self.indice_zone(zone))
        self.p_pluie = np.append(self.p_pluie, False)
        self.p_stock = np.append(self.p_stock, 0.0)
        self.p_cap = np.append(self.p_cap, capacite)
        for nom in ("p_hs", "p_inondable", "p_visite", "p_deborde"):
            setattr(self, nom, np.append(getattr(self, nom), False))
        self.p_historique = np.vstack([self.p_historique, np.zeros((1, FENETRE_QUALITE), dtype=bool)])
        self.p_voisins = np.vstack([self.p_voisins, np.full((1, self.p_voisins.shape[1]), -1, dtype=np.int64)])
        return k

    def _relier_voisins(self) -> None:
        pts = list(self.points.values())
        k = self.params.simulation.precollecte.detour_max_points
        if len(pts) < 2 or k == 0:
            return
        from scipy.spatial import cKDTree

        lat0 = math.radians(float(np.mean([p.lat for p in pts])))
        xy = np.array([[p.lon * 111_320 * math.cos(lat0), p.lat * 111_320] for p in pts])
        _, idx = cKDTree(xy).query(xy, k=min(k + 1, len(pts)))
        idx = np.atleast_2d(idx)[:, 1:]
        self.p_voisins[:, : idx.shape[1]] = idx

    def _semer_depotoirs(self, stock_m3: float) -> None:
        """Stock initial réparti au prorata de la population, en dépotoirs de taille variable (log-normale) ;
        une part déjà signalée, une part déjà validée."""
        pop = self.g["population"]
        if stock_m3 <= 0 or not len(pop):
            return
        moyen = self.params.simulation.volume_depotoir_m3
        volumes = stock_m3 * pop / max(pop.sum(), 1.0)
        nombres = np.maximum(1, np.round(volumes / moyen)).astype(np.int64)
        groupes = np.repeat(np.arange(len(pop)), nombres)
        tailles = self.rng.lognormal(0, 0.6, len(groupes))
        somme = np.bincount(groupes, weights=tailles, minlength=len(pop))
        tailles *= (volumes / np.maximum(somme, 1e-12))[groupes]
        idx = self._creer(groupes, tailles)
        d = self.depotoirs
        tirage = self.rng.random(len(idx))
        sig = idx[tirage < PART_SIGNALEE_INITIALE + PART_VERIFIEE_INITIALE]
        d.statut[sig] = SIGNALE
        d.signale[sig] = 0
        d.fiabilite[sig] = self.tirer_fiabilite(len(sig))
        ver = idx[tirage < PART_VERIFIEE_INITIALE]
        d.statut[ver] = VERIFIE
        d.verifie[ver] = 0
        d.volume_valide[ver] = d.volume[ver]
        d.volume_estime[ver] = d.volume[ver]
        d.camion[ver] = d.volume[ver] > self.params.simulation.brigade.seuil_camion_m3
        dernier = np.cumsum(nombres) - 1  # chaque voisinage jette d'abord sur son dernier dépotoir
        self.g["depotoir"][:] = idx[dernier]

    def _ajouter_sites(self, groupes: np.ndarray) -> None:
        """Sites candidats de dépotoirs à 100–600 m de chaque voisinage ; proximité des lieux sensibles calculée
        une seule fois pour tous."""
        n = len(groupes)
        if not n:
            return
        k = SITES_PAR_VOISINAGE
        lon, lat = decaler(self.g["lon"][groupes][:, None], self.g["lat"][groupes][:, None],
                           self.rng.uniform(100, 600, (n, k)), self.rng.uniform(0, 2 * math.pi, (n, k)))
        sensible = self.sensibilite(lon.ravel(), lat.ravel()).reshape(n, k)
        self.sites_lon = np.vstack([self.sites_lon, lon])
        self.sites_lat = np.vstack([self.sites_lat, lat])
        self.sites_sensible = np.vstack([self.sites_sensible, sensible])

    def _creer(self, groupes: np.ndarray, volumes: np.ndarray) -> np.ndarray:
        """Nouveaux dépotoirs (un par entrée de `groupes`), sur un site candidat tiré au hasard."""
        j = self.rng.integers(SITES_PAR_VOISINAGE, size=len(groupes))
        return self.depotoirs.ajouter(self.sites_lon[groupes, j], self.sites_lat[groupes, j], volumes,
                                      self.g["zone"][groupes], groupes, self.jour_courant, self.sites_sensible[groupes, j])

    # ------------------------------------------------------------------ outils

    def t(self, volume_m3: float) -> float:
        return float(volume_m3) * self.params.dechets.densite_kg_m3 / 1000

    def taux_debordement(self) -> np.ndarray:
        jours = min(max(self.jour_courant, 1), FENETRE_QUALITE)
        return self.p_historique.sum(axis=1) / jours

    def tirer_fiabilite(self, k: int) -> np.ndarray:
        sig = self.params.simulation.signalements
        sources = list(sig.parts_sources)
        if not k or not sources:
            return np.ones(k)
        parts = np.array([sig.parts_sources[x] for x in sources])
        choix = self.rng.choice(len(sources), size=k, p=parts / parts.sum())
        return np.array([sig.fiabilite_sources.get(x, 0.5) for x in sources])[choix]

    def attraction(self) -> np.ndarray:
        """Un dépotoir validé et laissé au-delà du délai critique attire d'autres dépôts (prolifération)."""
        b = self.params.simulation.brigade
        i = self.g["depotoir"]
        d = self.depotoirs
        valide = (i >= 0) & np.isin(d.statut[np.maximum(i, 0)], (VERIFIE, EN_EVACUATION))
        retard = np.maximum(self.jour_courant - d.verifie[np.maximum(i, 0)] - b.delai_critique_jours, 0)
        return np.where(valide, 1.0 + np.minimum(retard * b.proliferation_jour, 1.0), 1.0)

    def deposer_sauvage(self, volumes: np.ndarray) -> None:
        """Volumes jetés par voisinage : sur le dépotoir du moment, ou un nouveau s'il est plein, enlevé, ou au hasard."""
        jetant = np.flatnonzero(volumes > 1e-12)
        if not len(jetant):
            return
        d = self.depotoirs
        idx = self.g["depotoir"]
        plafond = PLAFOND_DEPOTOIR * self.params.simulation.volume_depotoir_m3
        courant = idx[jetant]
        ok = courant >= 0
        cible = np.maximum(courant, 0)
        nouveau = ~ok | (d.statut[cible] >= RESORBE) | (d.volume[cible] > plafond) \
            | (self.rng.random(len(jetant)) < NOUVEAU_SITE_JOUR)
        if nouveau.any():
            neufs = jetant[nouveau]
            idx[neufs] = self._creer(neufs, np.zeros(len(neufs)))
        np.add.at(d.volume, idx[jetant], volumes[jetant])
        self.jour.sauvage_ajoute_t += self.t(volumes[jetant].sum())

    @property
    def sauvage(self) -> dict[str, float]:
        """Volume en dépôts sauvages par zone (m³) — utilisé par l'arbitrage NSGA-II."""
        v = self.depotoirs.volume_par_zone(len(self.zones))
        return {z: float(v[k]) for k, z in enumerate(self.zones)}

    def camion_loue(self, k: int) -> Camion:
        f = self.params.flotte
        c = Camion(self, f"location-{k + 1:02d}", "location", f.location_capacite_t, 0.0, 0.0, {}, 0)
        c.engage = True
        c.libre_t = self.leviers.voyages_location * f.location_capacite_t * self.facteur_capacite
        self.jour.couts["location"] += f.location_cout_jour_fcfa
        return c

    def noter(self, genre: str, message: str) -> None:
        if self.journaliser:
            self.journal.append({"jour": self.jour_courant + 1, "type": genre, "message": message})

    def declencher(self, raison: str, message: str, noter: bool = True) -> None:
        """Événement structurant : la mairie réoptimise les passages du jour (noté au début de l'épisode)."""
        if raison in self.declencheurs:
            return
        self.declencheurs.add(raison)
        self.jour.reoptimisations += 1
        if noter and raison not in self.declencheurs_veille:
            self.noter("reoptimisation", message)

    # ------------------------------------------------------------------ événements datés

    def _appliquer_evenements(self) -> None:
        j = self.jour_courant + 1  # jour affiché (1 = premier jour)
        for ev in self.evenements.get(j, []):
            if ev.type == "pluies":
                for k in range(ev.jour, (ev.fin or ev.jour) + 1):
                    self.jours_pluie.setdefault(k, []).append((ev.secteur, ev.facteur_vitesse))
                ou = f" sur {ev.secteur}" if ev.secteur else ""
                vitesse = f", vitesse des camions × {ev.facteur_vitesse:g}" if ev.facteur_vitesse else ""
                self.noter("pluies", f"Début des pluies{ou} (jusqu'au jour {ev.fin}){vitesse}")
            elif ev.type == "depotoir":
                self._depotoir_signale(ev)
            elif ev.type == "pic_signalements":
                for k in range(ev.jour, (ev.fin or ev.jour) + 1):
                    self.jours_pic[k] = ev.facteur or 1.0
                self.noter("signalements", f"Pic de signalements × {ev.facteur:g} jusqu'au jour {ev.fin}")
            elif ev.type == "panne":
                dispo = [c for c in self.camions if c.panne_jours == 0]
                self.random.shuffle(dispo)
                vises = [c for c in dispo if c.id_ in set(ev.camions_ids or [])]
                touches = vises or dispo[: ev.camions or len(ev.camions_ids or []) or 1]
                for c in touches:
                    c.panne_jours = ev.duree_jours or 1
                    self.jour.couts["reparation"] += self.params.simulation.mairie.cout_reparation_fcfa
                self.declencheurs_veille.discard("panne")
                noms = f" ({', '.join(c.id_ for c in vises)})" if vises else ""
                self.declencher("panne", f"Panne de {len(touches)} camion(s){noms} pour {ev.duree_jours} jours : "
                                         "tournées réaffectées")
            elif ev.type == "nouveau_quartier":
                self._nouveau_quartier(ev)
        # Pluie : toute la ville (saison, événement sans secteur) ou seulement certaines zones.
        averses = self.jours_pluie.get(j, [])
        ville = self.params.reseau.saison == Saison.PLUIES or any(sect is None for sect, _ in averses)
        zones = {self._indices[z] for z in (self._zone_connue(sect) for sect, _ in averses if sect) if z is not None}
        self.pluie_zone = np.full(len(self.zones), ville)
        self.pluie_zone[list(zones)] = True
        self.p_pluie = self.pluie_zone[self.p_zone] if len(self.p_zone) else self.p_pluie
        pluie = bool(self.pluie_zone.any())
        if pluie and not self.pluie and j > 1:
            self.declencher("pluies", "Pluies : points inondables contournés, capacité des camions réduite")
        if not pluie and self.pluie:
            self.noter("pluies", "Fin des pluies")
        self.pluie = pluie
        vitesses = [v for _, v in averses if v]
        self.facteur_pic = self.jours_pic.get(j, 1.0)
        self.festif = any(p.debut <= j <= p.fin for p in self.params.simulation.menages.periodes_festives)
        # Plan calculé par temps sec, simulé sous la pluie : vitesse réduite, enlisements.
        baisse = min(vitesses) if vitesses else 1 - self.params.simulation.pluies.baisse_capacite_camions
        if ville:
            self.facteur_capacite = baisse if not self.plan_pluvieux or vitesses else 1.0
        elif self.pluie:  # averse locale : seuls les trajets dans les zones touchées ralentissent
            part = float(self.p_pluie.mean()) if len(self.p_pluie) else 0.0
            self.facteur_capacite = 1 - (1 - baisse) * part
        else:
            self.facteur_capacite = 1.0
        for jour_ouverture, gi, pid in list(self.ouvertures):
            if jour_ouverture == j:
                self._ouvrir_point(gi, pid)

    def _zone_connue(self, nom: str) -> str | None:
        """Nom de zone du modèle correspondant à `nom` (casse et accents ignorés), sinon None."""
        if nom in self._indices:
            return nom
        from app.ai.geocodage import normaliser

        cible = normaliser(nom)
        return next((z for z in self.zones if normaliser(z) == cible), None)

    def _depotoir_signale(self, ev: EvenementSim) -> None:
        """Dépotoir signalé par la console ou un agent : il entre directement dans la file de vérification."""
        g = self.g
        gi = int(np.argmin((g["lon"] - ev.lon) ** 2 + (g["lat"] - ev.lat) ** 2)) if len(g["lon"]) else 0
        lon, lat = np.array([ev.lon]), np.array([ev.lat])
        i = self.depotoirs.ajouter(lon, lat, np.array([ev.volume_m3]), int(g["zone"][gi]), gi, self.jour_courant,
                                   self.sensibilite(lon, lat))[0]
        d = self.depotoirs
        d.statut[i], d.signale[i], d.fiabilite[i] = SIGNALE, self.jour_courant, 0.95
        self.jour.signalements += 1
        lieu = f" ({ev.nom})" if ev.nom else ""
        sensible = " près d'un lieu sensible" if d.sensible[i] else ""
        self.noter("signalements", f"Dépotoir de {ev.volume_m3:g} m³ signalé{lieu}{sensible} : file de vérification")

    def _nouveau_quartier(self, ev: EvenementSim) -> None:
        poly = np.array(ev.polygone or [])
        lon, lat = float(poly[:, 0].mean()), float(poly[:, 1].mean())
        nom = ev.nom or f"Nouveau quartier (jour {ev.jour})"
        zi = self.indice_zone(nom)
        equipement = ev.equipement_routier if ev.equipement_routier is not None else 0.5
        valeurs = {"zone": zi, "population": float(ev.population or 0), "point": -1, "distance_km": 2.0, "lon": lon,
                   "lat": lat, "equipement": equipement, "abonnement": self.params.abonnement.taux_initial * 0.5,
                   "attente": 0.0, "demande": 0.0, "depotoir": -1}
        for cle, v in valeurs.items():
            self.g[cle] = np.append(self.g[cle], v)
        gi = len(self.g["population"]) - 1
        self._ajouter_sites(np.array([gi]))
        # Pré-collecteurs : quelques équipes s'installent, freinées par une desserte médiocre.
        self.equipes[zi] = self.params.precollecte.nb_precollecteurs * (ev.population or 0) \
            / max(self.params.population.total, 1) * equipement
        pid = f"QN-{len(self.quartiers) + 1:02d}"
        delai = 0 if ev.avec_point else self.params.simulation.mairie.delai_implantation_point_jours
        self.quartiers.append({"nom": nom, "polygone": ev.polygone, "population": ev.population, "jour": ev.jour,
                               "point": pid, "lon": lon, "lat": lat, "ouverture": ev.jour + delai})
        self.ouvertures.append((ev.jour + delai, gi, pid))
        self.declencher("nouveau_quartier", f"{nom} ({ev.population} hab.) intégré ; point de regroupement proposé "
                                            f"au centre, ouverture au jour {ev.jour + delai}")

    def _ouvrir_point(self, gi: int, pid: str) -> None:
        g = self.g
        cap = self.params.points_regroupement.capacite_m3 * max(1.0, g["population"][gi] / 5000)
        k = self._ajouter_point(pid, self.zones[g["zone"][gi]], float(g["lon"][gi]), float(g["lat"][gi]), cap,
                                dans_plan=False)
        autres = list(self.points.values())[:k]
        proches = np.argsort([(p.lon - g["lon"][gi]) ** 2 + (p.lat - g["lat"][gi]) ** 2 for p in autres]).astype(np.int64)
        n = self.p_voisins.shape[1]
        self.p_voisins[k, : min(n, len(proches))] = proches[:n]
        g["point"][gi], g["distance_km"][gi] = k, 0.4
        self.noter("point_ouvert", f"Point {pid} ouvert pour {self.zones[g['zone'][gi]]} : servi par les passages en plus")

    # ------------------------------------------------------------------ une journée

    def step(self) -> None:
        self.jour = Journee()
        self.declencheurs_veille, self.declencheurs = self.declencheurs, set()
        for camion in self.camions:
            camion.panne_jours = max(0, camion.panne_jours - 1)
        self._appliquer_evenements()
        self.mairie.ouvrir_journee()
        self.menages.step()
        self.precollecteurs.step()
        self.laabal.step()
        satures = int((self.p_stock >= 0.95 * self.p_cap).sum())
        if satures >= self.params.simulation.mairie.seuil_reoptimisation_satures:
            self.declencher("saturation", f"Pic de saturation : {satures} points pleins, passages en plus")
        self.mairie.faire_les_tournees()
        if self.leviers.subvention_fcfa > 0:  # subvention payée par la mairie pour chaque ménage abonné
            menages = float((self.g["population"] * self.g["abonnement"]).sum()) / self.params.population.taille_menage
            self.jour.couts["subvention"] += menages * self.leviers.subvention_fcfa / 30
        self.mairie.cloturer_budget()
        self.p_historique[:, self.jour_courant % FENETRE_QUALITE] = self.p_deborde
        self.p_deborde[:] = False
        self.p_visite[:] = False
        self.jour_courant += 1

    def etat(self) -> dict[str, float]:
        """Indicateurs de la journée qui vient de s'écouler."""
        j, d, g = self.jour, self.depotoirs, self.g
        pop = float(g["population"].sum()) or 1.0
        statut = d.vue("statut")
        actifs = statut < RESORBE
        budget_prorata = self.params.budget.mensuel_fcfa / 30 * self.jour_courant
        remplissage = self.p_stock / np.maximum(self.p_cap, 1e-9)
        etat = {
            "genere_t": j.genere_t,
            "precollecte_t": j.precollecte_t,
            "apport_volontaire_t": j.apport_volontaire_t,
            "collecte_t": j.collecte_t,
            "collecte_depotoirs_t": j.collecte_depotoirs_t,
            "sauvage_ajoute_t": j.sauvage_ajoute_t,
            "laabal_t": j.laabal_t,
            "resorption_informelle_t": j.resorption_informelle_t,
            "caniveaux_t": j.caniveaux_t,
            "stock_sauvage_m3": float(d.vue("volume")[actifs].sum()),
            "depotoirs_actifs": int(actifs.sum()),
            "depotoirs_non_signales": int((statut == DETECTE).sum()),
            "depotoirs_a_verifier": int((statut == SIGNALE).sum()),
            "depotoirs_valides_en_attente": int(((statut == VERIFIE) | (statut == EN_EVACUATION)).sum()),
            "depotoirs_resorbes": j.depotoirs_resorbes,
            "volume_resorbe_m3": j.volume_resorbe_m3,
            "signalements": j.signalements,
            "verifications": j.verifications,
            "fausses_alertes_ecartees": j.fausses_alertes_ecartees,
            "pieges_detectes": j.pieges_detectes,
            "doublons_filtres": j.doublons_filtres,
            "deplacements_evites": j.deplacements_evites,
            "taux_abonnement": float((g["population"] * g["abonnement"]).sum()) / pop,
            "couverture": (j.precollecte_t + j.apport_volontaire_t) / j.genere_t if j.genere_t else 0.0,
            "attente_precollecte_m3": float(g["attente"].sum()),
            "points_satures": int((remplissage >= 0.95).sum()),
            "points_en_alerte": int((remplissage >= self.params.simulation.points.seuil_alerte).sum()),
            "points_inaccessibles": int((self.p_hs | (self.p_inondable & self.p_pluie)).sum()),
            "collectes_reportees": j.collectes_reportees,
            "passages_supplementaires": j.passages_supplementaires,
            "camions_en_panne": j.camions_en_panne,
            "tournees_non_assurees": j.tournees_non_assurees,
            "reoptimisations": j.reoptimisations,
            "equipes_precollecte": float(self.equipes.sum()),
            "pluie": float(self.pluie),
            "mode_economie": float(self.mode_economie),
            "cout_fcfa": j.cout_fcfa,
            "cout_leviers_fcfa": j.cout_leviers_fcfa,
            "depenses_cumulees_fcfa": self.depenses_cumulees,
            "budget_consomme": self.depenses_cumulees / budget_prorata if budget_prorata else 0.0,
            "km": j.km,
        }
        for poste, v in j.couts.items():
            etat[f"cout_{poste}_fcfa"] = v
        return etat
