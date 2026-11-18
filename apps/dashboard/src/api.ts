import type { FeatureCollection } from 'geojson'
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

async function get<T>(chemin: string): Promise<T> {
  const r = await fetch(chemin)
  if (!r.ok) throw new Error(`${chemin} : HTTP ${r.status}`)
  return r.json() as Promise<T>
}

export const api = {
  sante: () => get<{ ok: boolean; version: string }>('/api/sante'),
  scenarios: () => get<string[]>('/api/scenarios'),
  inventaire: (scenario?: string) =>
    get<LigneParametre[]>(`/api/parametres/inventaire${scenario ? `?scenario=${encodeURIComponent(scenario)}` : ''}`),
  arrondissements: () => get<FeatureCollection>('/api/zone/arrondissements'),
  signalements: () => get<FeatureCollection>('/api/carte/signalements'),
  importer: async (fichier: File): Promise<BilanImport> => {
    const r = await fetch(`/api/import?source=${encodeURIComponent(fichier.name)}`, {
      method: 'POST',
      headers: { 'content-type': 'application/geo+json' },
      body: await fichier.text(),
    })
    return r.json()
  },
}
