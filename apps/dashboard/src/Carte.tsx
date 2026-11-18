import * as maplibregl from 'maplibre-gl'
import type { GeoJSONSource, Map as CarteML } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { FeatureCollection } from 'geojson'
import { useEffect, useRef, useState } from 'react'
import type { Plan } from './api'
import { lib, nombre } from './ui'

export const COULEURS_STATUT: Record<string, string> = {
  a_verifier: '#d97706',
  confirme: '#15803d',
  rejete: '#b91c1c',
  fusionne: '#6b7280',
  recu: '#2563eb',
}

/** Couleurs des camions (palette catégorielle, lisible sur fond de carte désaturé). */
export const COULEURS_CAMIONS = ['#2563eb', '#db2777', '#ea580c', '#0891b2', '#7c3aed', '#65a30d', '#be123c',
  '#0d9488', '#9333ea', '#ca8a04', '#4f46e5', '#c2410c']

export interface CouchesPlan { points: boolean; tournees: boolean; nonServis: boolean }

interface Props {
  arrondissements: FeatureCollection | null
  signalements: FeatureCollection | null
  plan?: Plan | null
  jour?: number
  couches?: CouchesPlan
  /** Événements en direct : routes fermées, quartiers ajoutés, brouillon de polygone (propriété `role`). */
  evenements?: FeatureCollection | null
  /** Si défini, un clic sur la carte appelle ce gestionnaire au lieu d'ouvrir les fiches. */
  surClic?: ((lon: number, lat: number) => void) | null
  surCartePrete?: (m: CarteML | null) => void
  surCamion?: (id: string) => void
}

const VIDE: FeatureCollection = { type: 'FeatureCollection', features: [] }

export function Carte({ arrondissements, signalements, plan = null, jour = 0, couches, evenements = null, surClic = null, surCartePrete, surCamion }: Props) {
  const selection = useRef(surCamion)
  selection.current = surCamion
  const clic = useRef<Props['surClic']>(null)
  clic.current = surClic
  const conteneur = useRef<HTMLDivElement>(null)
  const carte = useRef<CarteML | null>(null)
  const prete = useRef(false)
  const [indisponible, setIndisponible] = useState(false)
  const [fondIndisponible, setFondIndisponible] = useState(false)
  const donnees = useRef<Props>({ arrondissements, signalements, plan, jour, couches, evenements })
  donnees.current = { arrondissements, signalements, plan, jour, couches, evenements }

  useEffect(() => {
    if (!conteneur.current) return
    let m: CarteML
    try {
      m = new maplibregl.Map({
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
        layers: [
          { id: 'fond', type: 'background', paint: { 'background-color': '#f0f2ef' } },
          { id: 'osm', type: 'raster', source: 'osm', paint: { 'raster-saturation': -0.75, 'raster-opacity': 0.84 } },
        ],
      },
    })
    } catch {
      setIndisponible(true)
      return
    }
    m.on('error', (event) => {
      if ('sourceId' in event && event.sourceId === 'osm') setFondIndisponible(true)
    })
    m.on('sourcedata', (event) => {
      if (event.sourceId === 'osm' && event.sourceDataType === 'content') setFondIndisponible(false)
    })
    m.addControl(new maplibregl.NavigationControl(), 'top-right')
    m.addControl(new maplibregl.ScaleControl({ unit: 'metric' }))
    m.on('style.load', () => {
      m.addSource('arrondissements', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'arr-contour', type: 'line', source: 'arrondissements',
        paint: { 'line-color': '#526358', 'line-width': 1.5, 'line-dasharray': [4, 3] },
      })
      m.addLayer({
        id: 'arr-nom', type: 'symbol', source: 'arrondissements',
        layout: { 'text-field': ['get', 'nom'], 'text-size': 12 },
        paint: { 'text-color': '#1e3a8a', 'text-halo-color': '#fff', 'text-halo-width': 1.5 },
      })
      // Tournées sous les signalements, points et sites au-dessus.
      m.addSource('plan-tournees', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'plan-tournees', type: 'line', source: 'plan-tournees',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': ['get', 'couleur'], 'line-width': ['interpolate', ['linear'], ['zoom'], 11, 2, 15, 5],
          'line-opacity': 0.8 },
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
      m.addSource('plan-points', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'plan-points', type: 'circle', source: 'plan-points',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 11, 5, 15, 9],
          'circle-color': ['interpolate', ['linear'], ['get', 'remplissage'], 0, '#86efac', 0.7, '#15803d', 1, '#14532d'],
          'circle-stroke-color': ['case', ['get', 'nouveau'], '#f59e0b', '#ffffff'],
          'circle-stroke-width': ['case', ['get', 'nouveau'], 3, 1.5],
        },
      })
      m.addSource('plan-non-servis', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'plan-non-servis', type: 'circle', source: 'plan-non-servis',
        paint: { 'circle-radius': 7, 'circle-color': 'rgba(0,0,0,0)', 'circle-stroke-color': '#b91c1c',
          'circle-stroke-width': 2.5 },
      })
      m.addSource('plan-sites', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'plan-sites', type: 'circle', source: 'plan-sites',
        paint: { 'circle-radius': 9, 'circle-color': '#111827', 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 },
      })
      m.addLayer({
        id: 'plan-sites-nom', type: 'symbol', source: 'plan-sites',
        layout: { 'text-field': ['get', 'nom'], 'text-size': 12, 'text-offset': [0, 1.4], 'text-anchor': 'top' },
        paint: { 'text-color': '#111827', 'text-halo-color': '#fff', 'text-halo-width': 1.5 },
      })
      m.addSource('evenements', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'evt-quartiers', type: 'fill', source: 'evenements', filter: ['==', ['get', 'role'], 'quartier'],
        paint: { 'fill-color': '#f59e0b', 'fill-opacity': 0.18 },
      })
      m.addLayer({
        id: 'evt-contours', type: 'line', source: 'evenements',
        filter: ['in', ['get', 'role'], ['literal', ['quartier', 'brouillon']]],
        paint: { 'line-color': '#b45309', 'line-width': 2, 'line-dasharray': [2, 1.5] },
      })
      m.addLayer({
        id: 'evt-routes', type: 'line', source: 'evenements', filter: ['==', ['get', 'role'], 'route'],
        layout: { 'line-cap': 'round' },
        paint: { 'line-color': '#b91c1c', 'line-width': 5, 'line-opacity': 0.9, 'line-dasharray': [1.2, 1] },
      })
      m.addLayer({
        id: 'evt-sommets', type: 'circle', source: 'evenements', filter: ['==', ['get', 'role'], 'sommet'],
        paint: { 'circle-radius': 5, 'circle-color': '#b45309', 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 },
      })
      m.on('click', (e) => {
        if (clic.current) clic.current(e.lngLat.lng, e.lngLat.lat)
      })
      const popup = (e: maplibregl.MapLayerMouseEvent, lignes: [string, string?][]) => {
        const content = document.createElement('div')
        for (const [texte, classe] of lignes) {
          const el = document.createElement(classe === 'titre' ? 'h3' : 'p')
          el.textContent = texte
          if (classe && classe !== 'titre') el.className = classe
          content.append(el)
        }
        new maplibregl.Popup({ maxWidth: '300px' }).setLngLat(e.lngLat).setDOMContent(content).addTo(m)
      }
      m.on('click', 'plan-points', (e: maplibregl.MapLayerMouseEvent) => {
        if (clic.current) return
        const p = e.features?.[0]?.properties
        if (!p) return
        popup(e, [['Point de regroupement ' + p.id, 'titre'], ['Zone · ' + p.zone],
          [nombre(p.volume_m3_j) + ' m³/jour · ' + nombre(p.population) + ' habitants'],
          ['Remplissage au vidage · ' + Math.round(p.remplissage * 100) + ' %'],
          ['Vidé le jour ' + (Number(p.jour) + 1) + ' du cycle · ' + nombre(p.charge_t) + ' t'],
          [p.nouveau === true || p.nouveau === 'true' ? 'Nouveau par rapport au plan précédent' : 'Origine : estimée', 'note']])
      })
      m.on('click', 'plan-tournees', (e: maplibregl.MapLayerMouseEvent) => {
        if (clic.current) return
        const p = e.features?.[0]?.properties
        if (!p) return
        selection.current?.(p.camion)
        popup(e, [['Camion ' + p.camion, 'titre'], [p.voyages + ' voyage(s) · ' + nombre(p.charge_t) + ' t collectées'],
          [nombre(p.km) + ' km · ' + nombre(p.duree_h) + ' h de travail'], [nombre(p.cout_fcfa) + ' FCFA']])
      })
      m.on('click', 'plan-non-servis', (e: maplibregl.MapLayerMouseEvent) => {
        if (clic.current) return
        const p = e.features?.[0]?.properties
        if (!p) return
        popup(e, [['Besoin non servi', 'titre'], [p.raison], [p.detail ?? '']])
      })
      for (const couche of ['plan-points', 'plan-tournees', 'plan-non-servis']) {
        m.on('mouseenter', couche, () => (m.getCanvas().style.cursor = clic.current ? 'crosshair' : 'pointer'))
        m.on('mouseleave', couche, () => (m.getCanvas().style.cursor = clic.current ? 'crosshair' : ''))
      }
      m.on('click', 'sig', (e: maplibregl.MapLayerMouseEvent) => {
        if (clic.current) return
        const p = e.features?.[0]?.properties
        if (!p) return
        const motifs = JSON.parse(p.motifs ?? '[]') as { code: string; message: string }[]
        const content = document.createElement('div')
        const add = (tag: string, text: string, className?: string) => {
          const el = document.createElement(tag)
          el.textContent = text
          if (className) el.className = className
          content.append(el)
        }
        add('span', lib(p.statut), 'badge ' + p.statut)
        add('span', lib(p.origine), 'badge ' + p.origine)
        add('h3', 'Dépôt · ' + lib(p.type_depot))
        add('small', '#' + p.id)
        add('p', lib(p.volume) + ' · ' + p.volume_m3 + ' m³')
        add('small', new Date(p.cree_le).toLocaleString('fr-FR'))
        for (const motif of motifs) add('p', lib(motif.code) + ' · ' + motif.message)
        new maplibregl.Popup({ maxWidth: '300px' }).setLngLat(e.lngLat).setDOMContent(content).addTo(m)
      })
      m.on('mouseenter', 'sig', () => (m.getCanvas().style.cursor = clic.current ? 'crosshair' : 'pointer'))
      m.on('mouseleave', 'sig', () => (m.getCanvas().style.cursor = clic.current ? 'crosshair' : ''))
      prete.current = true
      appliquer(m, donnees.current)
      surCartePrete?.(m)
    })
    carte.current = m
    return () => { prete.current = false; carte.current = null; surCartePrete?.(null); m.remove() }
  }, [surCartePrete])

  useEffect(() => {
    if (carte.current && prete.current) appliquer(carte.current, { arrondissements, signalements, plan, jour, couches, evenements })
  }, [arrondissements, signalements, plan, jour, couches, evenements])

  useEffect(() => {
    const canvas = carte.current?.getCanvas()
    if (canvas) canvas.style.cursor = surClic ? 'crosshair' : ''
  }, [surClic])

  return <><div ref={conteneur} className="carte" aria-label="Carte de Ouagadougou" />
    {(indisponible || fondIndisponible) && <p className="map-error" role="status">{indisponible
      ? 'La carte nécessite WebGL. Les données restent accessibles dans la file et les rapports.'
      : 'Fond OpenStreetMap indisponible.'}</p>}</>
}

function appliquer(m: CarteML, d: Props) {
  const fixer = (id: string, data: FeatureCollection) => (m.getSource(id) as GeoJSONSource | undefined)?.setData(data)
  fixer('arrondissements', d.arrondissements ?? VIDE)
  fixer('evenements', d.evenements ?? VIDE)
  fixer('signalements', d.signalements ?? VIDE)
  const c = d.couches ?? { points: true, tournees: true, nonServis: true }
  const plan = d.plan
  const jour = plan?.jours.find(j => j.jour === d.jour) ?? plan?.jours[0]
  fixer('plan-points', plan && c.points ? {
    type: 'FeatureCollection',
    features: plan.points.map(p => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [p.lon, p.lat] },
      properties: { ...p } })),
  } : VIDE)
  fixer('plan-tournees', jour && c.tournees ? {
    type: 'FeatureCollection',
    features: jour.tournees.map((t, i) => ({ type: 'Feature', geometry: { type: 'LineString', coordinates: t.geometrie },
      properties: { camion: t.camion, voyages: t.voyages, charge_t: t.charge_t, km: t.km, duree_h: t.duree_h,
        cout_fcfa: t.cout_fcfa, couleur: COULEURS_CAMIONS[i % COULEURS_CAMIONS.length] } })),
  } : VIDE)
  fixer('plan-non-servis', plan && c.nonServis ? {
    type: 'FeatureCollection',
    features: plan.non_servis.filter(n => n.lon !== undefined && n.lat !== undefined).map(n => ({
      type: 'Feature', geometry: { type: 'Point', coordinates: [n.lon as number, n.lat as number] },
      properties: {
        raison: n.raison,
        detail: [n.zone, n.volume_m3_j !== undefined ? n.volume_m3_j + ' m³/j' : '',
          n.charge_non_collectee_t !== undefined ? n.charge_non_collectee_t + ' t non collectées' : '']
          .filter(Boolean).join(' · '),
      },
    })),
  } : VIDE)
  const sites = new Map<string, [number, number]>()
  if (plan && c.tournees) {
    for (const t of jour?.tournees ?? []) {
      for (const a of t.arrets) if (a.type === 'depot' || a.type === 'vidage') sites.set(a.nom, [a.lon, a.lat])
    }
  }
  fixer('plan-sites', {
    type: 'FeatureCollection',
    features: [...sites].map(([nom, coordinates]) => ({ type: 'Feature', geometry: { type: 'Point', coordinates },
      properties: { nom } })),
  })
}
