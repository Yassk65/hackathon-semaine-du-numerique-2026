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
  arrets: Arret[]
  geometrie: [number, number][]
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
  demande: { methode: string; origine: Origine; population: number; perimetre: string }
  points: PointPlan[]
  jours: { jour: number; solveur: string; tournees: TourneePlan[] }[]
  non_servis: NonServi[]
  indicateurs: Indicateurs
  controles: Controle[]
  difference?: { plan_precedent: number; conserves: number; ajoutes: number; retires: number; part_conservee: number } | null
  surcharges?: Record<string, unknown> | null
}

export const apiPlan = {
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
}

export interface InterventionSimulation extends LeviersCrise { jour: number }
export const apiSimulation = {
  lancer: (demande: { plan_id?: number; scenario?: string; jours?: number; intervention?: InterventionSimulation }) => get<Simulation>('/api/simulation', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(demande),
  }),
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
}

// ------------------------------------------------------------------ événements en direct

export interface TypeCamion { type: string; nombre: number; en_panne: number; capacite_t: number; cout_km_fcfa: number; cout_jour_fcfa: number }
export interface QuartierAjoute { nom: string; population: number; polygone: [number, number][] }
/** Sous-ensemble des paramètres utile aux événements (le reste est transmis tel quel). */
export interface ParametresBase {
  population: { total: number }
  abonnement: { taux_initial: number }
  flotte: { types: TypeCamion[] }
  reseau: { saison: 'seche' | 'pluies'; fermer_non_revetu_pluies: boolean; troncons_fermes: number[] }
  quartiers_ajoutes: QuartierAjoute[]
  budget: { mensuel_fcfa: number }
  points_regroupement: { nb_max: number }
  frequences: { vidage_points_jours: number }
}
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
  calculer: (scenario: string, surcharges: Record<string, unknown>) => get<Plan>('/api/plan/calculer', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scenario, surcharges: Object.keys(surcharges).length ? surcharges : null }),
  }),
}
