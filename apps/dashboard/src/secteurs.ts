import type { Feature, FeatureCollection, Geometry, Position } from 'geojson'
import type { Arret, Plan } from './api'

function dansAnneau([x,y]: Position, anneau: Position[]) {
  let dedans = false
  for (let i = 0, j = anneau.length - 1; i < anneau.length; j = i++) {
    const [ax, ay] = anneau[i], [bx, by] = anneau[j]
    if ((ay > y) !== (by > y) && x < (bx-ax)*(y-ay)/(by-ay)+ax) dedans = !dedans
  }
  return dedans
}
export function contient(g: Geometry, p: Position) {
  const polygones = g.type === 'MultiPolygon' ? g.coordinates : g.type === 'Polygon' ? [g.coordinates] : []
  return polygones.some(([bord,...trous]) => dansAnneau(p,bord) && !trous.some(t => dansAnneau(p,t)))
}
export const nomZone = (f: Feature) => String(f.properties?.nom ?? f.properties?.name ?? 'Zone sans nom')
export function secteurDe(zones: FeatureCollection | undefined, lon: number, lat: number) {
  const zone = zones?.features.find(f => contient(f.geometry, [lon, lat]))
  return zone ? nomZone(zone) : 'Hors zone identifiée'
}
export const arretLocal = (a: Arret, zone?: Feature) => !zone || contient(zone.geometry, [a.lon, a.lat])

export function planLocal(plan: Plan | null, zone?: Feature): Plan | null {
  if (!plan || !zone) return plan
  const nom = nomZone(zone)
  return { ...plan, points: plan.points.filter(p => contient(zone.geometry, [p.lon, p.lat])),
    non_servis: plan.non_servis.filter(n => n.lon != null && n.lat != null
      ? contient(zone.geometry, [n.lon, n.lat]) : n.zone === nom),
    jours: plan.jours.map(j => ({ ...j, tournees: j.tournees.filter(t =>
      t.arrets.some(a => (a.type === 'point' || a.type === 'depotoir') && arretLocal(a, zone))) })) }
}
