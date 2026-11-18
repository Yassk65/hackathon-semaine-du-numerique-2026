import * as maplibregl from 'maplibre-gl'
import type { GeoJSONSource, Map as CarteML } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { FeatureCollection } from 'geojson'
import { useEffect, useRef } from 'react'

export const COULEURS_STATUT: Record<string, string> = {
  a_verifier: '#d97706',
  confirme: '#15803d',
  rejete: '#b91c1c',
  fusionne: '#6b7280',
  recu: '#2563eb',
}

interface Props {
  arrondissements: FeatureCollection | null
  signalements: FeatureCollection | null
}

const VIDE: FeatureCollection = { type: 'FeatureCollection', features: [] }

export function Carte({ arrondissements, signalements }: Props) {
  const conteneur = useRef<HTMLDivElement>(null)
  const carte = useRef<CarteML | null>(null)
  const prete = useRef(false)
  const donnees = useRef<Props>({ arrondissements, signalements })
  donnees.current = { arrondissements, signalements }

  useEffect(() => {
    if (!conteneur.current) return
    const m = new maplibregl.Map({
      container: conteneur.current,
      center: [-1.5197, 12.3714],
      zoom: 11.5,
      style: {
        version: 8,
        // Fond OSM en ligne pour le socle ; remplacé par un PMTiles local (hors connexion) ensuite.
        sources: {
          osm: {
            type: 'raster',
            tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
            tileSize: 256,
            maxzoom: 19,
            attribution: '© contributeurs OpenStreetMap (ODbL)',
          },
        },
        layers: [{ id: 'osm', type: 'raster', source: 'osm', paint: { 'raster-saturation': -0.6 } }],
      },
    })
    m.addControl(new maplibregl.NavigationControl(), 'top-right')
    m.addControl(new maplibregl.ScaleControl({ unit: 'metric' }))
    m.on('load', () => {
      m.addSource('arrondissements', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'arr-contour', type: 'line', source: 'arrondissements',
        paint: { 'line-color': '#1e3a8a', 'line-width': 1.5, 'line-dasharray': [3, 2] },
      })
      m.addLayer({
        id: 'arr-nom', type: 'symbol', source: 'arrondissements',
        layout: { 'text-field': ['get', 'nom'], 'text-size': 12 },
        paint: { 'text-color': '#1e3a8a', 'text-halo-color': '#fff', 'text-halo-width': 1.5 },
      })
      m.addSource('signalements', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'sig', type: 'circle', source: 'signalements',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['get', 'volume_m3'], 0, 4, 6, 10],
          'circle-color': ['match', ['get', 'statut'], ...Object.entries(COULEURS_STATUT).flat(), '#000'] as unknown as maplibregl.ExpressionSpecification,
          'circle-stroke-color': ['match', ['get', 'origine'], 'synthetique', '#7c3aed', '#fff'],
          'circle-stroke-width': 1.5,
          'circle-opacity': 0.85,
        },
      })
      m.on('click', 'sig', (e: maplibregl.MapLayerMouseEvent) => {
        const p = e.features?.[0]?.properties
        if (!p) return
        const motifs = JSON.parse(p.motifs ?? '[]') as { code: string; message: string }[]
        const html = `<b>${p.statut}</b> · <i>${p.origine}</i><br>${p.type_depot} · ${p.volume} (${p.volume_m3} m³)<br>`
          + `<small>${p.cree_le}</small>`
          + (motifs.length ? `<ul>${motifs.map((x) => `<li><code>${x.code}</code> ${x.message}</li>`).join('')}</ul>` : '')
        new maplibregl.Popup().setLngLat(e.lngLat).setHTML(html).addTo(m)
      })
      m.on('mouseenter', 'sig', () => (m.getCanvas().style.cursor = 'pointer'))
      m.on('mouseleave', 'sig', () => (m.getCanvas().style.cursor = ''))
      prete.current = true
      appliquer(m, donnees.current)
    })
    carte.current = m
    return () => m.remove()
  }, [])

  useEffect(() => {
    if (carte.current && prete.current) appliquer(carte.current, { arrondissements, signalements })
  }, [arrondissements, signalements])

  return <div ref={conteneur} className="carte" />
}

function appliquer(m: CarteML, d: Props) {
  ;(m.getSource('arrondissements') as GeoJSONSource | undefined)?.setData(d.arrondissements ?? VIDE)
  ;(m.getSource('signalements') as GeoJSONSource | undefined)?.setData(d.signalements ?? VIDE)
}
