import type { FeatureCollection } from 'geojson'
import type { Map as CarteML } from 'maplibre-gl'

export const palette = {
  depotoir: '#bb4c25', signalement: '#765396', groupe: '#50386b', archive: '#717781',
  collecte: '#186992', itineraire: '#67837f', actif: '#125535', besoin: '#ae3547', site: '#303d47',
}
export const chaleur = ['#94c9ba', '#f3d676', '#df9e47', '#915a25'] as const

export function ajouterPoints(m: CarteML, vide: FeatureCollection) {
  m.addSource('densite', { type: 'geojson', data: vide })
  m.addLayer({
    id: 'densite', type: 'heatmap', source: 'densite', layout: { visibility: 'none' },
    paint: {
      'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 9, 18, 15, 38],
      'heatmap-opacity': 0.78,
      'heatmap-color': ['interpolate', ['linear'], ['heatmap-density'], 0, 'rgba(148,201,186,0)',
        0.15, chaleur[0], 0.42, chaleur[1], 0.72, chaleur[2], 1, chaleur[3]],
    },
  }, 'plan-tournees')
  for (const [source, couleur, couche] of [
    ['plan-points', palette.collecte, 'plan-points'], ['signalements', palette.groupe, 'sig'],
  ] as const) {
    m.addSource(source, { type: 'geojson', data: vide, cluster: true,
      ...(source === 'signalements' && { clusterProperties: {
        confirmes: ['+', ['case', ['==', ['get', 'statut'], 'confirme'], 1, 0]],
      } }),
      clusterRadius: source === 'plan-points' ? 74 : 58, clusterMaxZoom: 16 })
    m.addLayer({ id: source + '-groupes', type: 'circle', source, filter: ['has', 'point_count'],
      paint: { 'circle-radius': ['step', ['get', 'point_count'], 13, 10, 16, 100, 20],
        'circle-color': source === 'signalements'
          ? ['case', ['==', ['get', 'confirmes'], ['get', 'point_count']], palette.depotoir, couleur] : couleur,
        'circle-stroke-width': 2, 'circle-stroke-color': '#ffffff' } })
    m.addLayer({ id: source + '-nombre', type: 'symbol', source, filter: ['has', 'point_count'],
      layout: { 'text-field': ['to-string', ['get', 'point_count']], 'text-font': ['Arial Bold'],
        'text-size': 11, 'text-allow-overlap': true, 'text-ignore-placement': true },
      paint: { 'text-color': '#ffffff' } })
    m.addLayer({ id: couche, type: 'circle', source, filter: ['!', ['has', 'point_count']],
      paint: { 'circle-radius': 6, 'circle-color': source === 'plan-points' ? palette.collecte
        : ['match', ['get', 'statut'], 'confirme', palette.depotoir, ['rejete', 'fusionne'], palette.archive,
          palette.signalement],
        'circle-stroke-color': '#ffffff', 'circle-stroke-width': 1.8 } })
  }
}
