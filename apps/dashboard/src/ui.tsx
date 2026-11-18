import { useEffect, useState } from 'react'

const labels: Record<string, string> = {
  reference: 'Référence', panne_camions: 'Panne de camions', saison_pluies: 'Saison des pluies',
  crise_jury: 'Crise combinée', hausse_abonnements: 'Hausse des abonnements', budget_reduit: 'Budget réduit',
  nouveau_quartier: 'Nouveau quartier', a_verifier: 'À vérifier', confirme: 'Confirmé', rejete: 'Rejeté',
  fusionne: 'Fusionné', recu: 'Reçu', synthetique: 'Synthétique', estimee: 'Estimée', menager: 'Ménager',
  vegetaux: 'Végétaux', serieux: 'sérieux', critique: 'critique', attention: 'attention', remettre_a_verifier: 'Remettre à vérifier',
}
export function lib(value: string) {
  const words = value.replaceAll('_', ' ').toLocaleLowerCase('fr')
  return labels[value] ?? (words.charAt(0).toLocaleUpperCase('fr') + words.slice(1))
}
export const nombre = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 4 }).format
export const date = (value: string) => new Date(value).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })
export function Badge({ value }: { value: string }) {
  return <span className={'badge ' + value}>{lib(value)}</span>
}
const paths = {
  carte: 'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2z M9 3v16 M15 5v16',
  file: 'M9 5h11v15H4V5h2 M8 3h6v4H8z M7 13l2 2 4-5 M14 14h3',
  scenarios: 'M3 6h6m4 0h8 M3 12h12m4 0h2 M3 18h3m4 0h11 M9 3v6m6 0v6m-9 0v6',
  comparaison: 'M4 20V9h4v11z M10 20V4h4v16z M16 20v-8h4v8z',
  rapports: 'M6 3h9l4 5v13H6z M14 3v6h5 M9 13h7 M9 17h7',
  simulation: 'M3 20h18 M4 16l5-6 4 3 6-8',
  comptes: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M2 21v-1a6 6 0 0 1 12 0v1 M17 11h5 M19.5 8.5v5',
  journal: 'M3 11a9 9 0 1 1 2 7 M3 4v7h7 M12 7v6l4 2',
  upload: 'M12 16V3m-5 5 5-5 5 5 M4 15v5h16v-5',
  camion: 'M2 6h12v11H2z M14 10h4l4 4v3h-8 M8 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M20 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
  pluie: 'M6 15a4 4 0 1 1 1-8 6 6 0 0 1 11-1 4.5 4.5 0 0 1 0 9 M8 18l-1 3m6-3-1 3m6-3-1 3',
  photo: 'M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
  zone: 'M3 6l9-4 9 5-3 12-12 2z', layers: 'M3 8l9-5 9 5-9 5z M3 12l9 5 9-5 M3 16l9 5 9-5',
}
export type IconName = keyof typeof paths
export function Icon({ name }: { name: IconName }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>
}

// A key ties each result to its scenario, selected record or data revision.
export function useResource<T>(key: string, load: () => Promise<T>): { data?: T; error?: string } {
  const [result, setResult] = useState<{ key: string; data?: T; error?: string }>()
  useEffect(() => {
    let active = true
    load().then(data => { if (active) setResult({ key, data }) })
      .catch((e: Error) => { if (active) setResult({ key, error: e.message }) })
    return () => { active = false }
  }, [key, load])
  return result?.key === key ? result : {}
}
export function Etat({ error, loading, empty }: { error?: string; loading?: boolean; empty?: string }) {
  if (error) return <div className="notice error" role="alert">Chargement impossible · {error}</div>
  if (loading || empty) return <p className="empty" role="status">{loading ? 'Chargement…' : empty}</p>
  return null
}
