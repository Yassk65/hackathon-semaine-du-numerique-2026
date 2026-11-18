import type { FeatureCollection, Point } from 'geojson'
// Client minimal de l'API (voir /docs sur l'API pour la liste complète).

export type Statut = 'recu' | 'a_verifier' | 'confirme' | 'fusionne' | 'rejete'
export type Origine = 'synthetique' | 'estimee' | 'terrain'

export interface LigneParametre {
  chemin: string
  valeur: unknown
  unite: string
  source: string
  statut: 'provisoire' | 'confirme'
  description: string
}

export interface BilanImport {
  source: string
  lisible: boolean
  message?: string
  total?: number
  bilan?: Record<string, number>
}

export interface Signalement {
  id: string
  equipe?: string | null
  statut: Statut
  origine: Origine
  cree_le: string
  type_depot: string
  volume: string
  volume_m3: number
  motifs: { code: string; message: string }[]
  score_priorite: number | null
  photo: boolean
}
export type Signalements = FeatureCollection<Point, Signalement>
export interface Dossier extends Omit<Signalement, 'statut' | 'photo'> {
  lat: number
  lon: number
  photo_recue: number
}
export type ActionLaabal = 'confirmer' | 'fusionner' | 'rejeter'
export interface Decision {
  decision: ActionLaabal
  motif: string
  equipe: string
  cible_id?: string
}
export interface Rejet {
  id: number
  recu_le: string
  code: string
  message: string
  canal: string
  source: string | null
}

async function get<T>(chemin: string, options?: RequestInit): Promise<T> {
  const r = await fetch(chemin, options)
  if (!r.ok) {
    const body = await r.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : `${chemin} · HTTP ${r.status}`)
  }
  return r.json() as Promise<T>
}

export const api = {
  sante: () => get<{ ok: boolean; version: string }>('/api/sante'),
  scenarios: () => get<string[]>('/api/scenarios'),
  inventaire: (scenario?: string) =>
    get<LigneParametre[]>(`/api/parametres/inventaire${scenario ? `?scenario=${encodeURIComponent(scenario)}` : ''}`),
  arrondissements: () => get<FeatureCollection>('/api/zone/arrondissements'),
  signalements: () => get<Signalements>('/api/carte/signalements'),
  file: () => get<Dossier[]>('/api/laabal/file?limite=-1'),
  historique: (id: string) => get<(Decision & { decide_le: string })[]>(`/api/signalements/${encodeURIComponent(id)}/historique`),
  decider: (id: string, decision: Decision) => get(`/api/signalements/${encodeURIComponent(id)}/decision`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(decision),
  }),
  journal: () => get<Rejet[]>('/api/rejets-techniques'),
  importer: async (fichier: File): Promise<BilanImport> => {
    return get<BilanImport>(`/api/import?source=${encodeURIComponent(fichier.name)}`, {
      method: 'POST',
      headers: { 'content-type': 'application/geo+json' },
      body: await fichier.text(),
    })
  },
}

// ------------------------------------------------------------------ plan de gestion

export interface PointPlan {
  id: string
  lon: number
  lat: number
  jour: number
  volume_m3_j: number
  population: number
  remplissage: number
  charge_t: number
  existant: boolean
  nouveau: boolean
  zone: string
  origine: Origine
}
export interface Arret {
  type: 'depot' | 'vidage' | 'point' | 'depotoir'
  nom: string
  lon: number
  lat: number
  arrivee_min: number
  charge_t?: number
  charge_bord_t?: number
}
export interface TourneePlan {
  camion: string
  type: string
  capacite_t: number
  duree_h: number
  charge_t: number
  voyages: number
  km: number
  cout_fcfa: number
  cout_equipage_fcfa?: number
  cout_km_fcfa?: number
  tarif_km_fcfa?: number
  arrets: Arret[]
  geometrie: [number, number][]
}
/** Détail des coûts d'un plan (backend/app/plan/calcul.py · detail_couts). */
export interface CoutsPlan {
  perimetre: string; jours_cycle: number; methode: string
  equipages_j_fcfa: number; kilometres_j_fcfa: number; total_j_fcfa: number; tonnes_j: number
  cout_par_tonne_fcfa: number | null; cout_par_tonne_motif: string | null
  camions_jour: number; doublons_facturation_evites: number
  par_type: { type: string; camions_jour: number; km: number; sorties: number; tonnes: number }[]
  tarifs: { type: string; cout_jour_fcfa: number; cout_km_fcfa: number; capacite_t: number; statut: 'provisoire' | 'confirme' }[]
  source_tarifs: string
  investissement_points: { points_a_installer: number; cout_unitaire_fcfa: number; total_fcfa: number; note: string }
  simulateur: string
}
export interface Controle { nom: string; ok: boolean; detail: string }
export interface NonServi {
  type: string
  raison: string
  lon?: number
  lat?: number
  zone?: string
  id?: string
  nom?: string
  mailles?: number
  population?: number
  volume_m3_j?: number
  charge_t?: number
  charge_non_collectee_t?: number
  jour?: number
}
export interface Indicateurs {
  population: number
  production_t_j: number
  precollecte_t_j: number
  collecte_t_j: number
  couverture_precollecte: number
  points: number
  points_nouveaux: number
  camions_disponibles: number
  camions_utilises_max: number
  km_j: number
  cout_j_fcfa: number
  cout_fixe_j_fcfa?: number
  cout_km_j_fcfa?: number
  cout_mensuel_fcfa: number
  budget_mensuel_fcfa: number
  cout_par_tonne_fcfa: number | null
  depotoirs_confirmes: number
}
export interface Plan {
  id: number
  scenario: string
  nom: string
  calcule_le: string
  duree_s: number
  solveurs: { placement: string[]; tournees: string[] }
  demande: { methode: string; origine: Origine; population: number; perimetre: string
    batiments?: number; surface_batie_m2?: number; source_bati?: { jeu?: string; confiance_min?: number } }
  points: PointPlan[]
  jours: { jour: number; solveur: string; tournees: TourneePlan[] }[]
  non_servis: NonServi[]
  indicateurs: Indicateurs
  couts?: CoutsPlan
  controles: Controle[]
  difference?: { plan_precedent: number; conserves: number; ajoutes: number; retires: number; part_conservee: number } | null
  surcharges?: Record<string, unknown> | null
}

export const apiPlan = {
  liste: () => get<{ id: number; scenario: string; surcharges?: Record<string, unknown> | null }[]>('/api/plans'),
  parId: (id: number) => get<Plan>('/api/plans/' + id),
  dernier: async (): Promise<Plan | null> => {
    const r = await fetch('/api/plan/dernier')
    if (r.status === 404) return null
    if (!r.ok) throw new Error(`/api/plan/dernier · HTTP ${r.status}`)
    return r.json() as Promise<Plan>
  },
  calculer: (scenario: string) => get<Plan>('/api/plan/calculer', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ scenario }),
  }),
}

// ------------------------------------------------------------------ simulation

export interface Intervalle { moyenne: number; p10: number; p90: number }
export interface Serie { moyenne: number[]; p10: number[]; p90: number[] }
export interface Simulation {
  intervention?: InterventionSimulation | null
  stock_final_par_zone_m3?: Record<string, Intervalle>
  plan_id: number
  scenario_plan: string
  scenario_parametres: string
  parametres: string
  jours: number
  repetitions: number
  graine: number
  duree_s: number
  synthese: Record<string, Intervalle>
  indicateurs: Record<string, Serie>
  hypotheses: string[]
  origine: Origine
  couts_par_poste?: Record<string, Intervalle>
  budget?: { mensuel_fcfa: number; enveloppe_horizon_fcfa: number; seuil_alerte: number }
  journal?: EntreeJournal[]
  evenements?: EvenementSimulation[]
  nouveaux_quartiers?: { nom: string; population: number; jour: number; point: string; ouverture: number }[]
  lieux_sensibles?: string
}

export interface EntreeJournal { jour: number; type: string; message: string }

/** Événement daté injecté dans la simulation (spécification §3). */
export interface EvenementSimulation {
  type: 'pluies' | 'panne' | 'nouveau_quartier' | 'pic_signalements' | 'depotoir'
  jour: number
  secteur?: string | null
  facteur_vitesse?: number | null
  camions_ids?: string[] | null
  lon?: number | null
  lat?: number | null
  volume_m3?: number | null
  fin?: number | null
  camions?: number | null
  duree_jours?: number | null
  nom?: string | null
  population?: number | null
  polygone?: [number, number][] | null
  equipement_routier?: number | null
  facteur?: number | null
}

export interface InterventionSimulation extends LeviersCrise { jour: number }
export interface DemandeSimulation {
  plan_id?: number
  scenario?: string
  jours?: number
  intervention?: InterventionSimulation
  evenements?: EvenementSimulation[]
}
export const apiSimulation = {
  lancer: (demande: DemandeSimulation) => get<Simulation>('/api/simulation', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(demande),
  }),
  /** État simulé au jour donné, en GeoJSON ouvert (téléchargé tel quel). */
  exporter: async (demande: DemandeSimulation & { jour?: number }): Promise<Blob> => {
    const r = await fetch('/api/simulation/geojson', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(demande),
    })
    if (!r.ok) throw new Error(`Export GeoJSON · HTTP ${r.status}`)
    return r.blob()
  },
}

// ------------------------------------------------------------------ IA 8.5 : diagnostic et arbitrage

export interface Constat {
  code: string
  gravite: 'critique' | 'serieux' | 'attention' | 'info'
  titre: string
  message: string
  chiffres: Record<string, number>
}
export interface Diagnostic {
  plan_id: number
  scenario: string
  resume: string
  constats: Constat[]
  leviers: { levier: string; titre: string; pourquoi: string }[]
  methode: string
}
export interface LeviersCrise { renfort_laabal: number; camions_location: number; subvention_fcfa: number }
export interface Compromis {
  leviers: LeviersCrise
  collecte_t_j: number
  risque: number
  cout_mensuel_fcfa: number
  dans_budget: boolean
}
export interface Arbitrage {
  plan_id: number
  horizon_jours: number
  evaluations: number
  duree_s: number
  methode: string
  sans_levier: Omit<Compromis, 'leviers' | 'dans_budget'>
  front: Compromis[]
  recommande: Compromis | null
  explication: string
  surcharges_plan: Record<string, unknown> | null
  origine: Origine
}

export const apiIA = {
  diagnostic: (planId: number) => get<Diagnostic>(`/api/ia/diagnostic?plan_id=${planId}`),
  arbitrage: (planId: number) => get<Arbitrage>('/api/ia/arbitrage', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ plan_id: planId }),
  }),
  appliquer: (scenario: string, surcharges: Record<string, unknown>) => get<Plan>('/api/plan/calculer', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ scenario, surcharges }),
  }),
  // Console d'événements en langage naturel et import intelligent (types plus bas)
  console: (demande: { texte: string; plan_id?: number; jour?: number; jours?: number }) => get<ReponseConsole>('/api/ia/console', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(demande),
  }),
  importer: (fichier: File, appliquer: boolean) => get<RapportImport>(
    `/api/import/intelligent?nom=${encodeURIComponent(fichier.name)}&appliquer=${appliquer}`,
    { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: fichier }),
  donnees: () => get<{ type: 'FeatureCollection'; features: { properties: Record<string, unknown> }[] }>('/api/import/intelligent/donnees'),
  vider: () => get<Record<string, number>>('/api/import/intelligent/vider', { method: 'POST' }),
}

// ------------------------------------------------------------------ événements en direct

export interface TypeCamion { type: string; nombre: number; en_panne: number; capacite_t: number; cout_km_fcfa: number; cout_jour_fcfa: number }
export interface QuartierAjoute { nom: string; population: number; polygone: [number, number][] }
/** Sous-ensemble des paramètres utile aux événements (le reste est transmis tel quel). */
export interface ParametresBase {
  population: { total: number }
  abonnement: { taux_initial: number }
  flotte: { types: TypeCamion[] }
  reseau: { saison: 'seche' | 'pluies'; fermer_non_revetu_pluies: boolean; troncons_fermes: number[]
    penalite_non_revetu_pluies: number; baisse_vitesse_pluies: number }
  quartiers_ajoutes: QuartierAjoute[]
  budget: { mensuel_fcfa: number }
  points_regroupement: { nb_max: number; existants: PointAjoute[] }
  frequences: { vidage_points_jours: number }
  optimisation?: { algorithme: AlgorithmeOptimisation }
}
export type AlgorithmeOptimisation = 'graphes' | 'ortools'
export interface ComparaisonAlgorithme {
  algorithme: AlgorithmeOptimisation; duree_s: number; solveurs: { placement: string[]; tournees: string[] }
  controles_ok: number; controles: number; non_servis: number; collecte_t_j: number; couverture_precollecte: number
  points: number; camions_utilises_max: number; km_j: number; cout_j_fcfa: number; cout_par_tonne_fcfa: number | null
}
/** Point de regroupement imposé (en service ou ajouté par l'opérateur sur la carte). */
export interface PointAjoute { nom: string; lon: number; lat: number; note?: string }
export interface Troncon {
  way_id: number
  longueur_m: number
  revetu: boolean
  revetement_deduit: boolean
  classe: string | null
  distance_m?: number
  geometrie: { type: 'MultiLineString'; coordinates: [number, number][][] }
}

export const apiEvenements = {
  parametres: (scenario: string) => get<ParametresBase>(`/api/parametres?scenario=${encodeURIComponent(scenario)}`),
  troncon: (lon: number, lat: number) => get<Troncon>(`/api/reseau/troncon?lon=${lon}&lat=${lat}`),
  comparerAlgorithmes: (scenario: string, surcharges: Record<string, unknown>) =>
    get<{ scenario: string; resultats: ComparaisonAlgorithme[] }>('/api/plan/comparer-algorithmes', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ scenario, surcharges: Object.keys(surcharges).length ? surcharges : null }) }),
  calculer: (scenario: string, surcharges: Record<string, unknown>) => get<Plan>('/api/plan/calculer', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scenario, surcharges: Object.keys(surcharges).length ? surcharges : null }),
  }),
}

// ------------------------------------------------------------------ IA : console d'événements et import intelligent

export interface ReponseConsole {
  actions: Record<string, unknown>
  evenements: EvenementSimulation[]
  lignes: string[]
  avertissements: string[]
  source: 'claude' | 'regles'
  remarque: string
  resume: string
  duree_s: number
}

export interface RapportImport {
  fichier: string
  format: string
  lisible: boolean
  lignes: number
  entite: string
  association: { champ: string; description: string; colonne: string; confiance: number; methode: string }[]
  methode: 'claude' | 'regles'
  remarque_ia: string
  comptes: { signalements: number; points_regroupement: number; zones: number }
  bilan_signalements: Record<string, number>
  geocodes: number
  ignores: number
  anomalies: { ligne: number | null; type: string; message: string }[]
  anomalies_par_type: Record<string, number>
  avertissements: string[]
  resume: string
  duree_s: number
  applique: boolean
}

