// Types alignés sur les schémas Pydantic de backend/app/simulation_mesa/schemas.py.
import type { FeatureCollection } from 'geojson'

export type Origine = 'terrain' | 'estimee' | 'synthetique'

export interface ParametresSimulation {
  arrondissement: string
  population: number | null
  taille_menage: number
  production_kg_hab_jour: number
  densite_kg_m3: number
  taux_abonnement: number // 0–1
  prix_abonnement_fcfa: number
  prix_reference_fcfa: number
  propension_depot_sauvage: number
  nb_camions: number | null
  capacite_camion_t: number
  voyages_max_jour: number
  distance_voyage_km: number
  cout_km_fcfa: number
  cout_jour_camion_fcfa: number
  cout_traitement_t_fcfa: number
  taux_panne_journalier: number
  frequence_passage_jours: number
  capacite_point_m3: number
  capacite_precollecte_m3_jour: number
  abonnes_par_precollecteur: number
  seuil_rentabilite_abonnes: number
  budget_mensuel_fcfa: number | null
  laabal_capacite_m3_jour: number | null
  renfort_laabal: number
  location_active: boolean
  cout_location_jour_fcfa: number
  volume_depotoir_m3: number
  stock_sauvage_initial_m3: number | null
  duree_jours: number
  repetitions: number
  graine: number
}

export interface EvenementPanne { type: 'panne'; jour: number; camions: number; duree_jours: number }
export interface EvenementPluies {
  type: 'pluies'; jour: number; fin: number | null; hausse_volumes: number; baisse_vitesse: number; part_points_inaccessibles: number
}
export interface EvenementQuartier {
  type: 'nouveau_quartier'; jour: number; nom: string; population: number; polygone: [number, number][] | null
  distance_point_m: number; point_dedie: boolean
}
export interface EvenementBudget { type: 'budget'; jour: number; facteur: number; camions_retires: number }
export type Evenement = EvenementPanne | EvenementPluies | EvenementQuartier | EvenementBudget
export type TypeEvenement = Evenement['type']

export interface DemandeSimulation { parametres: ParametresSimulation; evenements: Evenement[] }

export interface Intervalle { moyenne: number; p10: number; p90: number }
export interface SerieJournaliere { nom: string; unite: string; moyenne: number[]; p10: number[]; p90: number[] }
export interface NonServi { motif: string; volume_m3: number; jours: number }

export interface ResultatSimulation {
  arrondissement: string
  duree_jours: number
  repetitions: number
  graine: number
  duree_calcul_s: number
  origine: Origine
  origine_donnees_entree: Origine
  source_donnees: string
  kpis: Record<string, Intervalle>
  series: SerieJournaliere[]
  non_servis: NonServi[]
  journal: string[]
  hypotheses: string[]
  parametres: ParametresSimulation
  evenements: Evenement[]
  geojson: FeatureCollection & { metadata?: Record<string, unknown> }
}

export interface PointZone { nom: string; lon: number; lat: number; population: number; origine: Origine }
export interface TourneeZone { jour: number; camion: string; geometrie: [number, number][] }

/** Réponse de GET /api/simulations/parametres. */
export interface DefautsZone {
  parametres: ParametresSimulation
  zones: string[]
  commune: string
  origine_donnees_entree: Origine
  source_donnees: string
  provisoires: (keyof ParametresSimulation)[]
  points: PointZone[]
  tournees: TourneeZone[]
}

/** Un scénario affiché : A = actif (dernier calcul), B = figé comme référence. */
export interface ScenarioCalcule { libelle: string; demande: DemandeSimulation; resultat: ResultatSimulation; horsLigne: boolean }
