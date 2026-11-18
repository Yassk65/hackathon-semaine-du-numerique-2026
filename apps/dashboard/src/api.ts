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
