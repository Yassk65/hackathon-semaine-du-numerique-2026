import type { FeatureCollection } from 'geojson'
import type { AlgorithmeOptimisation, ParametresBase, PointAjoute, QuartierAjoute, Troncon } from './api'

/** Événements saisis en direct par le jury, appliqués au prochain recalcul (surcharges du scénario). */
export interface Evenements {
  population?: number
  abonnementPct?: number
  flotte?: Record<string, number>
  pannes: Record<string, number> // type de camion → nombre en panne
  saison: 'seche' | 'pluies' | null
  fermerNonRevetu: boolean | null
  vitessePluiesPct?: number // baisse de vitesse (%) sur toutes les voies en pluies
  penalitePluies?: number // multiplicateur du temps de parcours sur voies non revêtues en pluies
  routes: Troncon[]
  quartiers: QuartierAjoute[]
  points?: PointAjoute[] // points de regroupement ajoutés sur la carte (toujours ouverts)
  algorithme?: AlgorithmeOptimisation // optimiseur : algorithmes de graphes explicites ou OR-Tools
  brouillon: [number, number][] // sommets du quartier en cours de dessin
  budgetMfcfa: number | null
  nbMax: number | null
  vidageJours: number | null
}

export const AUCUN_EVENEMENT: Evenements = {
  pannes: {}, saison: null, fermerNonRevetu: null, routes: [], quartiers: [], points: [], brouillon: [],
  budgetMfcfa: null, nbMax: null, vidageJours: null,
}

export function nombreEvenements(e: Evenements, base: ParametresBase | null): number {
  const pannes = base ? base.flotte.types.filter(t => e.pannes[t.type] !== undefined && e.pannes[t.type] !== t.en_panne).length : 0
  return pannes + Number(e.population !== undefined) + Number(e.abonnementPct !== undefined)
    + Object.keys(e.flotte ?? {}).length + (e.saison && e.saison !== base?.reseau.saison ? 1 : 0)
    + (e.fermerNonRevetu !== null && e.fermerNonRevetu !== base?.reseau.fermer_non_revetu_pluies ? 1 : 0)
    + Number(e.vitessePluiesPct !== undefined) + Number(e.penalitePluies !== undefined)
    + Number(!!e.algorithme && e.algorithme !== (base?.optimisation?.algorithme ?? 'graphes'))
    + e.routes.length + e.quartiers.length + (e.points?.length ?? 0)
    + Number(e.budgetMfcfa !== null) + (e.nbMax ? 1 : 0) + (e.vidageJours ? 1 : 0)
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
  if (e.vitessePluiesPct !== undefined) reseau.baisse_vitesse_pluies = e.vitessePluiesPct / 100
  if (e.penalitePluies !== undefined) reseau.penalite_non_revetu_pluies = e.penalitePluies
  if (e.routes.length) reseau.troncons_fermes = [...new Set([...base.reseau.troncons_fermes, ...e.routes.map(r => r.way_id)])]
  if (Object.keys(reseau).length) s.reseau = reseau
  if (e.quartiers.length) s.quartiers_ajoutes = [...base.quartiers_ajoutes, ...e.quartiers]
  if (e.budgetMfcfa !== null) s.budget = { mensuel_fcfa: e.budgetMfcfa * 1e6 }
  const points: Record<string, unknown> = {}
  if (e.nbMax) points.nb_max = e.nbMax
  if (e.points?.length) points.existants = [...(base.points_regroupement.existants ?? []), ...e.points]
  if (Object.keys(points).length) s.points_regroupement = points
  if (e.vidageJours) s.frequences = { vidage_points_jours: e.vidageJours }
  if (e.algorithme && e.algorithme !== (base.optimisation?.algorithme ?? 'graphes')) s.optimisation = { algorithme: e.algorithme }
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
      ...(e.points ?? []).map(p => ({ type: 'Feature' as const, geometry: { type: 'Point' as const, coordinates: [p.lon, p.lat] },
        properties: { role: 'point-ajoute', nom: p.nom } })),
      ...(e.brouillon.length >= 2 ? [{ type: 'Feature' as const, geometry: { type: 'LineString' as const,
        coordinates: e.brouillon.length >= 3 ? fermer(e.brouillon) : e.brouillon }, properties: { role: 'brouillon' } }] : []),
      ...e.brouillon.map(p => ({ type: 'Feature' as const, geometry: { type: 'Point' as const, coordinates: p },
        properties: { role: 'sommet' } })),
    ],
  }
}
