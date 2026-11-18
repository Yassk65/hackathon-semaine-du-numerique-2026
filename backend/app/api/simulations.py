"""Routes du moteur Mesa : `POST /api/simulations/run` et les valeurs par défaut du tableau de scénarios."""

from fastapi import APIRouter, Request

from app.params.loader import charger
from app.simulation_mesa.donnees import TOUTE_LA_COMMUNE, zone_depuis_plan, zones_disponibles
from app.simulation_mesa.executer import simuler
from app.simulation_mesa.schemas import DemandeSimulation, ParametresSimulation, ResultatSimulation

router = APIRouter(prefix="/api/simulations", tags=["simulations"])


@router.get("/parametres")
def parametres_par_defaut(request: Request, arrondissement: str = "Baskuy") -> dict:
    """Paramètres par défaut d'une zone (issus de base.yaml et du dernier plan) + liste des zones."""
    cx = request.app.state.cx
    base = charger()
    zone = zone_depuis_plan(cx, arrondissement)
    t = base.flotte.types[0]
    p = ParametresSimulation(
        arrondissement=arrondissement,
        population=round(sum(q.population for q in zone.quartiers)),
        taille_menage=base.population.taille_menage, production_kg_hab_jour=base.dechets.production_kg_hab_jour,
        densite_kg_m3=base.dechets.densite_kg_m3, taux_abonnement=base.abonnement.taux_initial,
        prix_abonnement_fcfa=base.abonnement.prix_mensuel_fcfa, prix_reference_fcfa=base.abonnement.prix_reference_fcfa,
        propension_depot_sauvage=base.abonnement.propension_depot_sauvage, nb_camions=zone.nb_camions,
        capacite_camion_t=t.capacite_t, cout_km_fcfa=t.cout_km_fcfa, cout_jour_camion_fcfa=t.cout_jour_fcfa,
        taux_panne_journalier=base.flotte.taux_panne_journalier,
        frequence_passage_jours=base.frequences.vidage_points_jours,
        capacite_point_m3=base.points_regroupement.capacite_m3,
        budget_mensuel_fcfa=round(zone.budget_mensuel_fcfa), laabal_capacite_m3_jour=round(zone.laabal_m3_jour, 1),
        cout_location_jour_fcfa=base.flotte.location_cout_jour_fcfa,
        stock_sauvage_initial_m3=round(zone.stock_sauvage_initial_m3),
        duree_jours=base.simulation.duree_jours, repetitions=base.simulation.repetitions, graine=base.meta.graine,
    )
    provisoires = sorted(set(ParametresSimulation.model_fields) - {"arrondissement", "duree_jours", "repetitions", "graine"})
    confirmes = set(base.meta.confirmes)
    return {"parametres": p.model_dump(), "zones": zones_disponibles(cx), "commune": TOUTE_LA_COMMUNE,
            "origine_donnees_entree": zone.origine, "source_donnees": zone.source,
            "provisoires": [c for c in provisoires if c not in confirmes],
            "points": [{"nom": q.nom, "lon": q.lon, "lat": q.lat, "population": round(q.population), "origine": q.origine}
                       for q in zone.quartiers if q.a_un_point],
            "tournees": zone.tournees or []}


@router.post("/run", response_model=ResultatSimulation)
def lancer(demande: DemandeSimulation, request: Request) -> ResultatSimulation:
    return simuler(demande, request.app.state.cx)
