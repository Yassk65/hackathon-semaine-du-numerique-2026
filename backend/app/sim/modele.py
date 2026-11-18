"""Simulation multi-acteurs (Mesa 3), pas de temps d'un jour, graine fixe.

Acteurs et ordre d'une journée :
1. Mairie        : pannes aléatoires, camions de réserve affectés aux tournées orphelines.
2. Ménages       : production ; abonnement qui évolue vers un taux « désiré » (prix, distance au
                   point, qualité du service) ; les non-abonnés jettent une part en dépôt sauvage.
3. Pré-collecteurs (par zone) : collectent les abonnés dans la limite de leur capacité, livrent
                   au point de regroupement ; leurs effectifs suivent la rentabilité.
4. Points        : stockent ; ce qui déborde part en dépôt sauvage.
5. Camions       : suivent leur tournée du plan (jour du cycle) et vident les points.
6. Laabal        : résorbe les dépôts sauvages, les plus gros d'abord (après la disparition
                   informelle : brûlage, récupération, ruissellement).

Toutes les hypothèses viennent de `params/base.yaml` (provisoires) : la simulation compare des
scénarios À ÉVÉNEMENTS IDENTIQUES (même graine), elle ne prédit pas l'avenir au m³ près.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import mesa

from app.domain import Saison
from app.params.models import Parametres

FENETRE_QUALITE = 7  # jours de mémoire des débordements pour la satisfaction des abonnés
DISTANCE_CONFORT_KM = 0.5  # en deçà, la distance au point ne décourage pas l'abonnement
QUALITE_SANS_POINT = 0.6  # satisfaction quand aucun point n'est accessible


@dataclass(frozen=True)
class Leviers:
    """Décisions de crise testées par l'arbitrage (IA 8.5). Valeurs nulles = plan seul."""

    renfort_laabal: float = 0.0  # part de la capacité Laabal envoyée soulager les points saturés
    camions_location: int = 0  # camions loués : réserve en cas de panne, sinon vident les points les plus pleins
    subvention_fcfa: float = 0.0  # baisse du prix mensuel de l'abonnement, payée par la mairie
    voyages_location: int = 3  # voyages par jour d'un camion loué (hypothèse)


@dataclass
class Journee:
    """Flux et états d'un jour (volumes en m³, masses en t, coûts en FCFA)."""

    genere_t: float = 0.0
    precollecte_t: float = 0.0
    collecte_t: float = 0.0
    sauvage_ajoute_t: float = 0.0
    laabal_t: float = 0.0
    resorption_informelle_t: float = 0.0
    autres_filieres_t: float = 0.0
    cout_fcfa: float = 0.0
    cout_leviers_fcfa: float = 0.0
    km: float = 0.0
    camions_en_panne: int = 0
    tournees_non_assurees: int = 0


class PointRegroupement(mesa.Agent):
    def __init__(self, model: ModeleOuaga, id_: str, zone: str, capacite_m3: float) -> None:
        super().__init__(model)
        self.id_, self.zone, self.capacite = id_, zone, capacite_m3
        self.stock = 0.0
        self.debordements: deque[bool] = deque(maxlen=FENETRE_QUALITE)
        self._deborde_aujourdhui = False

    def recevoir(self, volume: float) -> float:
        """Ajoute du volume ; renvoie ce qui déborde (part en dépôt sauvage)."""
        place = max(self.capacite - self.stock, 0.0)
        pris = min(volume, place)
        self.stock += pris
        trop = volume - pris
        if trop > 1e-9:
            self._deborde_aujourdhui = True
        return trop

    def vider(self, volume_max: float) -> float:
        pris = min(self.stock, volume_max)
        self.stock -= pris
        return pris

    def cloturer_jour(self) -> None:
        self.debordements.append(self._deborde_aujourdhui)
        self._deborde_aujourdhui = False

    @property
    def taux_debordement(self) -> float:
        return sum(self.debordements) / len(self.debordements) if self.debordements else 0.0

    @property
    def sature(self) -> bool:
        return self.stock >= 0.95 * self.capacite


class GroupeMenages(mesa.Agent):
    """Ménages rattachés à un même point de regroupement (ou sans point accessible)."""

    def __init__(self, model: ModeleOuaga, zone: str, population: float, point: PointRegroupement | None,
                 distance_km: float | None) -> None:
        super().__init__(model)
        self.zone, self.population, self.point, self.distance_km = zone, population, point, distance_km
        self.abonnement = model.params.abonnement.taux_initial
        self.demande_precollecte = 0.0

    def taux_desire(self) -> float:
        a = self.model.params.abonnement
        prix_effectif = max(0.0, a.prix_mensuel_fcfa - self.model.leviers.subvention_fcfa)
        prix = math.exp(-a.sensibilite_prix * (prix_effectif - a.prix_reference_fcfa) / 1000)
        if self.point is None:
            return a.taux_initial * prix * QUALITE_SANS_POINT
        distance = math.exp(-a.sensibilite_distance * max(0.0, (self.distance_km or 0) - DISTANCE_CONFORT_KM))
        qualite = 1.0 - 0.5 * self.point.taux_debordement
        return min(0.95, a.taux_initial * prix * distance * qualite)

    def step(self) -> None:
        p, m = self.model.params, self.model
        a = p.abonnement
        self.abonnement += a.vitesse_adoption * (self.taux_desire() - self.abonnement)
        self.abonnement = min(max(self.abonnement, 0.0), 0.95)
        production = self.population * p.dechets.production_kg_hab_jour / p.dechets.densite_kg_m3
        if p.reseau.saison == Saison.PLUIES:
            production *= p.dechets.facteur_saison_pluies
        m.jour.genere_t += m.t(production)
        self.demande_precollecte = production * self.abonnement
        non_abonne = production - self.demande_precollecte
        sauvage = non_abonne * a.propension_depot_sauvage
        m.ajouter_sauvage(self.zone, sauvage)
        m.jour.autres_filieres_t += m.t(non_abonne - sauvage)


class PreCollecteurs(mesa.Agent):
    """Équipes de pré-collecte d'une zone (charrettes, tricycles)."""

    def __init__(self, model: ModeleOuaga, zone: str, equipes: float) -> None:
        super().__init__(model)
        self.zone, self.equipes = zone, equipes

    def step(self) -> None:
        p, m = self.model.params, self.model
        groupes = m.groupes_par_zone.get(self.zone, [])
        demande = sum(g.demande_precollecte for g in groupes)
        capacite = self.equipes * p.precollecte.capacite_m3 * p.precollecte.rotations_jour
        ratio = min(1.0, capacite / demande) if demande > 0 else 0.0
        for g in groupes:
            pris = g.demande_precollecte * ratio
            reste = g.demande_precollecte - pris
            m.ajouter_sauvage(self.zone, reste * p.abonnement.propension_depot_sauvage)
            m.jour.autres_filieres_t += m.t(reste * (1 - p.abonnement.propension_depot_sauvage))
            if g.point is None:  # aucun point accessible : la charrette décharge… dans la nature
                m.ajouter_sauvage(self.zone, pris)
                continue
            trop = g.point.recevoir(pris)
            m.jour.precollecte_t += m.t(pris - trop)
            m.ajouter_sauvage(self.zone, trop)
        # Rentabilité : en dessous du seuil d'abonnés par équipe, des équipes arrêtent ; au-dessus, d'autres arrivent.
        menages = sum(g.population * g.abonnement for g in groupes) / p.population.taille_menage
        if self.equipes > 0:
            par_equipe = menages / self.equipes
            seuil = p.precollecte.seuil_rentabilite_abonnes
            if par_equipe < seuil:
                self.equipes *= 0.99
            elif par_equipe > 1.5 * seuil:
                self.equipes *= 1.005


@dataclass
class TourneeCycle:
    points: list[str]
    capacite_t: float
    cout_fcfa: float
    km: float


class Camion(mesa.Agent):
    def __init__(self, model: ModeleOuaga, id_: str, tournees: dict[int, TourneeCycle]) -> None:
        super().__init__(model)
        self.id_, self.tournees = id_, tournees
        self.panne_jours = 0

    @property
    def disponible(self) -> bool:
        return self.panne_jours == 0

    def executer(self, tournee: TourneeCycle) -> None:
        m = self.model
        reste_m3 = tournee.capacite_t * 1000 / m.params.dechets.densite_kg_m3
        for pid in tournee.points:
            point = m.points.get(pid)
            if point is None or reste_m3 <= 0:
                continue
            pris = point.vider(reste_m3)
            reste_m3 -= pris
            m.jour.collecte_t += m.t(pris)
        m.jour.cout_fcfa += tournee.cout_fcfa
        m.jour.km += tournee.km


class Mairie(mesa.Agent):
    def step(self) -> None:
        m = self.model
        taux = m.params.flotte.taux_panne_journalier
        for c in m.camions:
            if c.panne_jours > 0:
                c.panne_jours -= 1
            elif m.random.random() < taux:
                c.panne_jours = m.random.randint(1, 3)
        m.jour.camions_en_panne = sum(not c.disponible for c in m.camions)

    def faire_les_tournees(self) -> None:
        m = self.model
        jour_cycle = m.jour_courant % m.n_jours
        prevues = [(c, c.tournees[jour_cycle]) for c in m.camions if jour_cycle in c.tournees]
        reserve = [c for c in m.camions if c.disponible and jour_cycle not in c.tournees]
        loues = m.leviers.camions_location
        for camion, tournee in prevues:
            if camion.disponible:
                camion.executer(tournee)
            elif reserve:  # un camion de réserve reprend la tournée du camion en panne
                reserve.pop().executer(tournee)
            elif loues > 0:  # sinon un camion loué la reprend
                loues -= 1
                camion.executer(tournee)
            else:
                m.jour.tournees_non_assurees += 1
        # Camions loués restants : ils vident les points les plus pleins.
        if loues > 0:
            cap_m3 = (loues * m.leviers.voyages_location * m.params.flotte.location_capacite_t * 1000
                      / m.params.dechets.densite_kg_m3)
            for point in sorted(m.points.values(), key=lambda x: x.stock, reverse=True):
                if cap_m3 <= 0:
                    break
                pris = point.vider(cap_m3)
                cap_m3 -= pris
                m.jour.collecte_t += m.t(pris)
        cout = m.leviers.camions_location * m.params.flotte.location_cout_jour_fcfa
        m.jour.cout_fcfa += cout
        m.jour.cout_leviers_fcfa += cout


class Laabal(mesa.Agent):
    def step(self) -> None:
        m = self.model
        p = m.params.laabal
        # Disparition hors Laabal (brûlage, récupération, ruissellement) : comptée à part.
        r = m.params.simulation.resorption_informelle_jour
        for zone in m.sauvage:
            disparu = m.sauvage[zone] * r
            m.sauvage[zone] -= disparu
            m.jour.resorption_informelle_t += m.t(disparu)
        capacite = p.effectif * p.capacite_m3_agent_jour
        # Renfort : une part de la brigade soulage les points saturés avant qu'ils ne débordent.
        renfort = capacite * m.leviers.renfort_laabal
        capacite -= renfort
        for point in sorted(m.points.values(), key=lambda x: x.stock / x.capacite, reverse=True):
            if renfort <= 0 or point.stock < 0.8 * point.capacite:
                break
            pris = point.vider(min(renfort, point.stock - 0.5 * point.capacite))
            renfort -= pris
            m.jour.laabal_t += m.t(pris)
        capacite += renfort  # le renfort non utilisé retourne aux dépôts sauvages
        for zone in sorted(m.sauvage, key=m.sauvage.get, reverse=True):
            if capacite <= 0:
                break
            pris = min(m.sauvage[zone], capacite)
            m.sauvage[zone] -= pris
            capacite -= pris
            m.jour.laabal_t += m.t(pris)


class ModeleOuaga(mesa.Model):
    def __init__(self, params: Parametres, plan: dict, graine: int, leviers: Leviers | None = None) -> None:
        super().__init__(rng=graine)
        self.params = params
        self.leviers = leviers or Leviers()
        self.n_jours = max(1, len(plan.get("jours", [])))
        self.jour_courant = 0
        self.jour = Journee()
        cap_point = params.points_regroupement.capacite_m3

        self.points = {p["id"]: PointRegroupement(self, p["id"], p.get("zone", "?"), cap_point) for p in plan["points"]}
        self.groupes: list[GroupeMenages] = []
        for p in plan["points"]:
            self.groupes.append(GroupeMenages(self, p.get("zone", "?"), p["population"], self.points[p["id"]],
                                              p.get("distance_moy_m", 500) / 1000))
        for n in plan.get("non_servis", []):
            if n.get("type") == "mailles" and n.get("population"):
                self.groupes.append(GroupeMenages(self, n.get("zone", "?"), n["population"], None, None))
        self.groupes_par_zone: dict[str, list[GroupeMenages]] = {}
        for g in self.groupes:
            self.groupes_par_zone.setdefault(g.zone, []).append(g)

        # Stock initial de dépôts sauvages et équipes de pré-collecte : au prorata de la population.
        pop_zone = {z: sum(g.population for g in gs) for z, gs in self.groupes_par_zone.items()}
        total = sum(pop_zone.values()) or 1.0
        self.sauvage = {z: params.simulation.stock_sauvage_initial_m3 * v / total for z, v in pop_zone.items()}
        self.precollecteurs = [PreCollecteurs(self, z, params.precollecte.nb_precollecteurs * v / total)
                               for z, v in pop_zone.items()]

        tournees: dict[str, dict[int, TourneeCycle]] = {}
        for j in plan.get("jours", []):
            for t in j["tournees"]:
                tournees.setdefault(t["camion"], {})[j["jour"]] = TourneeCycle(
                    [a["nom"] for a in t["arrets"] if a["type"] == "point"],
                    t["voyages"] * t["capacite_t"], t["cout_fcfa"], t["km"])
        disponibles = [f"{ty.type}-{k + 1:02d}" for ty in params.flotte.types for k in range(ty.disponibles)]
        self.camions = [Camion(self, cid, tournees.get(cid, {})) for cid in disponibles]
        self.mairie = Mairie(self)
        self.laabal = Laabal(self)

    # ------------------------------------------------------------------ outils

    def t(self, volume_m3: float) -> float:
        return volume_m3 * self.params.dechets.densite_kg_m3 / 1000

    def ajouter_sauvage(self, zone: str, volume_m3: float) -> None:
        if volume_m3 > 0:
            self.sauvage[zone] = self.sauvage.get(zone, 0.0) + volume_m3
            self.jour.sauvage_ajoute_t += self.t(volume_m3)

    # ------------------------------------------------------------------ une journée

    def step(self) -> None:
        self.jour = Journee()
        self.mairie.step()
        for g in self.groupes:
            g.step()
        for pc in self.precollecteurs:
            pc.step()
        self.mairie.faire_les_tournees()
        if self.leviers.subvention_fcfa > 0:  # subvention payée par la mairie pour chaque ménage abonné
            menages = sum(g.population * g.abonnement for g in self.groupes) / self.params.population.taille_menage
            cout = menages * self.leviers.subvention_fcfa / 30
            self.jour.cout_fcfa += cout
            self.jour.cout_leviers_fcfa += cout
        self.laabal.step()
        for p in self.points.values():
            p.cloturer_jour()
        self.jour_courant += 1

    def etat(self) -> dict[str, float]:
        """Indicateurs de la journée qui vient de s'écouler."""
        j = self.jour
        pop = sum(g.population for g in self.groupes) or 1.0
        stock = sum(self.sauvage.values())
        return {
            "genere_t": j.genere_t,
            "precollecte_t": j.precollecte_t,
            "collecte_t": j.collecte_t,
            "sauvage_ajoute_t": j.sauvage_ajoute_t,
            "laabal_t": j.laabal_t,
            "resorption_informelle_t": j.resorption_informelle_t,
            "stock_sauvage_m3": stock,
            "depotoirs_actifs": math.ceil(stock / self.params.simulation.volume_depotoir_m3),
            "taux_abonnement": sum(g.population * g.abonnement for g in self.groupes) / pop,
            "couverture": j.precollecte_t / j.genere_t if j.genere_t else 0.0,
            "points_satures": sum(p.sature for p in self.points.values()),
            "camions_en_panne": j.camions_en_panne,
            "tournees_non_assurees": j.tournees_non_assurees,
            "equipes_precollecte": sum(pc.equipes for pc in self.precollecteurs),
            "cout_fcfa": j.cout_fcfa,
            "cout_leviers_fcfa": j.cout_leviers_fcfa,
            "km": j.km,
        }
