import type { FeatureCollection } from 'geojson'
import type { ParametresBase, QuartierAjoute, Troncon } from './api'

/** Événements saisis en direct par le jury, appliqués au prochain recalcul (surcharges du scénario). */
export interface Evenements {
  population?: number
  abonnementPct?: number
  flotte?: Record<string, number>
  pannes: Record<string, number> // type de camion → nombre en panne
  saison: 'seche' | 'pluies' | null
  fermerNonRevetu: boolean | null
  routes: Troncon[]
  quartiers: QuartierAjoute[]
  brouillon: [number, number][] // sommets du quartier en cours de dessin
  budgetMfcfa: number | null
  nbMax: number | null
  vidageJours: number | null
}

export const AUCUN_EVENEMENT: Evenements = {
  pannes: {}, saison: null, fermerNonRevetu: null, routes: [], quartiers: [], brouillon: [],
  budgetMfcfa: null, nbMax: null, vidageJours: null,
}

export function nombreEvenements(e: Evenements, base: ParametresBase | null): number {
  const pannes = base ? base.flotte.types.filter(t => e.pannes[t.type] !== undefined && e.pannes[t.type] !== t.en_panne).length : 0
  return pannes + Number(e.population !== undefined) + Number(e.abonnementPct !== undefined)
    + Object.keys(e.flotte ?? {}).length + (e.saison && e.saison !== base?.reseau.saison ? 1 : 0)
    + (e.fermerNonRevetu !== null && e.fermerNonRevetu !== base?.reseau.fermer_non_revetu_pluies ? 1 : 0)
    + e.routes.length + e.quartiers.length + Number(e.budgetMfcfa !== null) + (e.nbMax ? 1 : 0) + (e.vidageJours ? 1 : 0)
}

/** Surcharges à envoyer à POST /api/plan/calculer (les listes remplacent celles du scénario). */
export function surcharges(e: Evenements, base: ParametresBase | null): Record<string, unknown> {
  if (!base) return {}
  const s: Record<string, unknown> = {}
  if (e.population !== undefined) s.population = { total: e.population }
  if (e.abonnementPct !== undefined) s.abonnement = { taux_initial: e.abonnementPct / 100 }
  if (Object.keys(e.flotte ?? {}).length || base.flotte.types.some(t => e.pannes[t.type] !== undefined && e.pannes[t.type] !== t.en_panne)) {
    s.flotte = { types: base.flotte.types.map(t => {
      const nombre = e.flotte?.[t.type] ?? t.nombre
      return { ...t, nombre, en_panne: Math.min(nombre, e.pannes[t.type] ?? t.en_panne) }
    }) }
  }
  const reseau: Record<string, unknown> = {}
  if (e.saison && e.saison !== base.reseau.saison) reseau.saison = e.saison
  if (e.fermerNonRevetu !== null && e.fermerNonRevetu !== base.reseau.fermer_non_revetu_pluies) {
    reseau.fermer_non_revetu_pluies = e.fermerNonRevetu
  }
  if (e.routes.length) reseau.troncons_fermes = [...new Set([...base.reseau.troncons_fermes, ...e.routes.map(r => r.way_id)])]
  if (Object.keys(reseau).length) s.reseau = reseau
  if (e.quartiers.length) s.quartiers_ajoutes = [...base.quartiers_ajoutes, ...e.quartiers]
  if (e.budgetMfcfa !== null) s.budget = { mensuel_fcfa: e.budgetMfcfa * 1e6 }
  if (e.nbMax) s.points_regroupement = { nb_max: e.nbMax }
  if (e.vidageJours) s.frequences = { vidage_points_jours: e.vidageJours }
  return s
}

/** Géométries à dessiner sur la carte (propriété `role` lue par les couches `evt-*`). */
export function geometries(e: Evenements): FeatureCollection {
  const fermer = (anneau: [number, number][]) => [...anneau, anneau[0]]
  return {
    type: 'FeatureCollection',
    features: [
      ...e.routes.map(r => ({ type: 'Feature' as const, geometry: r.geometrie, properties: { role: 'route' } })),
      ...e.quartiers.map(q => ({ type: 'Feature' as const, geometry: { type: 'Polygon' as const, coordinates: [fermer(q.polygone)] },
        properties: { role: 'quartier', nom: q.nom } })),
      ...(e.brouillon.length >= 2 ? [{ type: 'Feature' as const, geometry: { type: 'LineString' as const,
        coordinates: e.brouillon.length >= 3 ? fermer(e.brouillon) : e.brouillon }, properties: { role: 'brouillon' } }] : []),
      ...e.brouillon.map(p => ({ type: 'Feature' as const, geometry: { type: 'Point' as const, coordinates: p },
        properties: { role: 'sommet' } })),
    ],
  }
}
