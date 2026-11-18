import * as maplibregl from 'maplibre-gl'
import type { GeoJSONSource, Map as CarteML } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerCarte from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import type { FeatureCollection } from 'geojson'
import { useEffect, useRef, useState } from 'react'
import type { Plan } from './api'
import { ajouterPoints, palette } from './couchesCarte'
import { nombre } from './ui'

maplibregl.setWorkerUrl(workerCarte)

/** Couleurs des camions (palette catégorielle, lisible sur fond de carte désaturé). */
export const COULEURS_CAMIONS = ['#2563eb', '#db2777', '#ea580c', '#0891b2', '#7c3aed', '#65a30d', '#be123c',
  '#0d9488', '#9333ea', '#ca8a04', '#4f46e5', '#c2410c']
/** Couleur stable d'un camion (même couleur pour son tracé et son marqueur, quel que soit l'ordre d'affichage). */
export function couleurCamion(id: string): string {
  let h = 0
  for (const c of id) h = (h * 31 + c.charCodeAt(0)) >>> 0
  return COULEURS_CAMIONS[h % COULEURS_CAMIONS.length]
}

export interface CouchesPlan { points: boolean; tournees: boolean; nonServis: boolean }
export interface GroupeCarte { collecte: boolean; ids: string[]; centre: [number, number]; zoom: number }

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
  thermique?: boolean
  surSignalement?: (ids: string[]) => void
  surGroupe?: (g: GroupeCarte) => void
  surCamion?: (id: string) => void
}

const VIDE: FeatureCollection = { type: 'FeatureCollection', features: [] }
const COUCHES_FOND_LOCAL = ['fond-commune', 'fond-piste', 'fond-locale', 'fond-secondaire', 'fond-principale', 'fond-contour', 'fond-reperes']

export function Carte({ arrondissements, signalements, plan = null, jour = 0, couches, evenements = null, surClic = null, surCartePrete, surCamion, thermique = false, surSignalement, surGroupe }: Props) {
  const groupe = useRef(surGroupe)
  const version = useRef(0)
  useEffect(() => { groupe.current = surGroupe }, [surGroupe])
  const selection = useRef(surCamion)
  selection.current = surCamion
  const inspecter = useRef(surSignalement)
  inspecter.current = surSignalement
  const clic = useRef<Props['surClic']>(null)
  clic.current = surClic
  const conteneur = useRef<HTMLDivElement>(null)
  const carte = useRef<CarteML | null>(null)
  const prete = useRef(false)
  const [indisponible, setIndisponible] = useState(false)
  const [fondLocal, setFondLocal] = useState<'chargement' | 'actif' | 'erreur' | null>(null)
  const donnees = useRef<Props>({ arrondissements, signalements, plan, jour, couches, evenements, thermique })
  donnees.current = { arrondissements, signalements, plan, jour, couches, evenements, thermique }

  useEffect(() => {
    if (!conteneur.current) return
    const force = new URLSearchParams(window.location.search).has('horsligne')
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
          { id: 'osm', type: 'raster', source: 'osm', layout: { visibility: force ? 'none' : 'visible' },
            paint: { 'raster-saturation': -0.75, 'raster-opacity': 0.84 } },
        ],
      },
    })
    } catch {
      setIndisponible(true)
      return
    }
    // Fond hors ligne : routes et contour tirés de l'instantané OSM local (servis par l'API), affichés quand
    // les tuiles openstreetmap.org échouent ou tardent (réseau du jour J), ou forcés par ?horsligne=1.
    let fondLocalActif = false
    let tuilesOk = false
    let rues: FeatureCollection | null = null
    const chargerRues = () => {
      const source = m.getSource('fond-rues') as GeoJSONSource | undefined
      if (!fondLocalActif || !rues || !source || m.getZoom() < 12) return
      const donnees = rues
      rues = null
      void source.setData(donnees).catch(() => { if (carte.current === m) rues = donnees })
    }
    m.on('zoomend', chargerRues)
    const appliquerFond = () => {
      fetch('/api/fond/carte.geojson?reperes=1').then(r => {
        if (!r.ok) throw new Error(String(r.status))
        return r.json()
      }).then(async (fc: FeatureCollection) => {
        if (carte.current !== m || !fondLocalActif) return
        const source = m.getSource('fond-local') as GeoJSONSource
        // Le réseau secondaire détaillé peut compter des dizaines de milliers de tronçons.
        // Montrer les grands axes dès que possible, puis compléter le fond.
        const apercu = fc.features.filter(f => f.properties?.role !== 'route' ||
          ['principale','secondaire'].includes(f.properties?.groupe))
        await source.setData({type:'FeatureCollection',features:apercu})
        if (carte.current !== m || !fondLocalActif) return
        for (const id of COUCHES_FOND_LOCAL) if (m.getLayer(id)) m.setLayoutProperty(id, 'visibility', 'visible')
        // En relais automatique, la couche en ligne reste active dessous : si ses tuiles arrivent, on y revient.
        if (force && m.getLayer('osm')) m.setLayoutProperty('osm', 'visibility', 'none')
        m.once('idle', () => { if (carte.current === m && fondLocalActif) setFondLocal('actif') })
        rues = {...fc,features:fc.features.filter(f => ['locale','piste'].includes(f.properties?.groupe))}
        chargerRues()
      }).catch(() => { if (carte.current === m && fondLocalActif) setFondLocal('erreur') })
    }
    const activerFondLocal = () => {
      if (fondLocalActif) return
      fondLocalActif = true
      setFondLocal('chargement')
      if (m.getSource('fond-local')) appliquerFond() // sinon : appliqué à la fin de « style.load »
    }
    if (force) activerFondLocal()
    m.on('error', (event) => {
      if ('sourceId' in event && event.sourceId === 'osm' && !tuilesOk) activerFondLocal()
    })
    // Délai compté à partir de la DEMANDE des tuiles (la carte peut mettre plusieurs secondes à démarrer).
    let minuterie = 0
    m.on('dataloading', (event) => {
      if ('sourceId' in event && event.sourceId === 'osm' && !minuterie) {
        minuterie = window.setTimeout(() => { if (!tuilesOk) activerFondLocal() }, 2500)
      }
    })
    m.on('data', (event) => {
      if (!('sourceId' in event) || event.sourceId !== 'osm' || !('tile' in event) || event.tile?.state !== 'loaded' || tuilesOk) return
      tuilesOk = true
      if (fondLocalActif && !force) { // les tuiles en ligne sont finalement arrivées : on revient au fond en ligne
        fondLocalActif = false
        setFondLocal(null)
        for (const id of COUCHES_FOND_LOCAL) if (m.getLayer(id)) m.setLayoutProperty(id, 'visibility', 'none')
        if (m.getLayer('osm')) m.setLayoutProperty('osm', 'visibility', 'visible')
      }
    })
    m.addControl(new maplibregl.NavigationControl(), 'top-right')
    m.addControl(new maplibregl.ScaleControl({ unit: 'metric' }))
    m.on('style.load', () => {
      m.addSource('fond-local', { type: 'geojson', data: VIDE, attribution: '© contributeurs OpenStreetMap (ODbL)' })
      m.addSource('fond-rues', { type:'geojson', data:VIDE })
      m.addLayer({ id: 'fond-commune', type: 'fill', source: 'fond-local', filter: ['==', ['get', 'role'], 'commune'],
        layout: { visibility: 'none' }, paint: { 'fill-color': '#ffffff', 'fill-opacity': 0.7 } })
      for (const [groupe, couleur, l11, l15] of [['piste', '#d6d3cb', 0.3, 1], ['locale', '#c9c6bd', 0.4, 2],
        ['secondaire', '#a8a395', 1, 4], ['principale', '#8a8473', 1.6, 6]] as const) {
        m.addLayer({ id: 'fond-' + groupe, type: 'line', source: groupe === 'piste' || groupe === 'locale' ? 'fond-rues' : 'fond-local',
          minzoom: groupe === 'piste' ? 14 : groupe === 'locale' ? 12 : 0,
          filter: ['==', ['get', 'groupe'], groupe], layout: { visibility: 'none', 'line-cap': 'round' },
          paint: { 'line-color': couleur, 'line-width': ['interpolate', ['linear'], ['zoom'], 11, l11, 15, l15] } })
      }
      m.addLayer({ id: 'fond-contour', type: 'line', source: 'fond-local', filter: ['==', ['get', 'role'], 'commune'],
        layout: { visibility: 'none' }, paint: { 'line-color': '#526358', 'line-width': 2 } })
      m.addLayer({ id:'fond-reperes', type:'symbol', source:'fond-local', minzoom:11,
        filter:['==',['get','role'],'repere'],
        layout:{visibility:'none','text-field':['get','nom'],'text-size':11,'text-max-width':12,
          'text-padding':['interpolate',['linear'],['zoom'],11,36,14,8]},
        paint:{'text-color':'#53655a','text-halo-color':'#fff','text-halo-width':1.6} })
      if (fondLocalActif) appliquerFond()
      m.addSource('arrondissements', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'arr-contour', type: 'line', source: 'arrondissements',
        paint: { 'line-color': '#718378', 'line-width': 1, 'line-dasharray': [4, 3] },
      })
      m.addLayer({
        id: 'arr-nom', minzoom: 11, type: 'symbol', source: 'arrondissements',
        layout: { 'text-field': ['coalesce',['get','nom'],['get','name']], 'text-size': 12 },
        paint: { 'text-color': '#415b4c', 'text-halo-color': '#fff', 'text-halo-width': 1.5 },
      })
      // Tournées sous les signalements, points et sites au-dessus.
      m.addSource('plan-tournees', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'plan-tournees', type: 'line', source: 'plan-tournees',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        // Une couleur par camion (même couleur que son marqueur animé).
        paint: { 'line-color': ['coalesce', ['get', 'couleur'], palette.itineraire],
          'line-width': ['interpolate', ['linear'], ['zoom'], 11, 1.5, 15, 3.2], 'line-opacity': 0.7 },
      })
      ajouterPoints(m, VIDE)
      m.addSource('plan-non-servis', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'plan-non-servis', type: 'circle', source: 'plan-non-servis',
        paint: { 'circle-radius': 6, 'circle-color': 'rgba(0,0,0,0)', 'circle-stroke-color': palette.besoin,
          'circle-stroke-width': 2.5 },
      })
      m.addSource('plan-sites', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'plan-sites', type: 'circle', source: 'plan-sites',
        paint: { 'circle-radius': 9, 'circle-color': palette.site, 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 },
      })
      m.addLayer({
        id: 'plan-sites-nom', minzoom: 15, type: 'symbol', source: 'plan-sites',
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
      m.addLayer({
        id: 'evt-points', type: 'circle', source: 'evenements', filter: ['==', ['get', 'role'], 'point-ajoute'],
        paint: { 'circle-radius': 8, 'circle-color': '#0f766e', 'circle-stroke-color': '#fde047', 'circle-stroke-width': 3 },
      })
      const cibles = ['sig', 'signalements-groupes', 'plan-points', 'plan-points-groupes',
        'plan-sites', 'plan-non-servis', 'plan-tournees']
      let fiche: maplibregl.Popup | undefined
      m.on('click', async e => {
        const requete = ++version.current
        fiche?.remove()
        if (clic.current) { clic.current(e.lngLat.lng, e.lngLat.lat); return }
        const objets = m.queryRenderedFeatures(e.point, { layers: cibles })
        const objet = objets[0]
        if (!objet) { inspecter.current?.([]); return }
        const p = objet.properties
        if (objet.layer.id.endsWith('-groupes') && objet.geometry.type === 'Point') {
          inspecter.current?.([])
          const source = m.getSource(objet.source) as GeoJSONSource
          try {
            const [zoom, membres] = await Promise.all([source.getClusterExpansionZoom(p.cluster_id),
              source.getClusterLeaves(p.cluster_id, p.point_count, 0)])
            if (carte.current === m && version.current === requete) groupe.current?.({ zoom,
              centre: [objet.geometry.coordinates[0], objet.geometry.coordinates[1]],
              collecte: objet.source === 'plan-points', ids: membres.map(f => String(f.properties?.id)) })
          } catch { /* La source a changé pendant le recalcul du plan. */ }
          return
        }
        if (objet.layer.id === 'sig') {
          inspecter.current?.([...new Set(objets.filter(f => f.layer.id === 'sig').map(f => String(f.properties.id)))])
          return
        }
        inspecter.current?.([])
        let titre: string
        let lignes: string[]
        switch (objet.layer.id) {
          case 'plan-tournees':
            selection.current?.(p.camion)
            return
          case 'plan-points':
            titre = 'Point de collecte ' + p.id
            lignes = [p.zone, nombre(p.volume_m3_j) + ' m³/jour · ' + nombre(p.population) + ' habitants',
              'Remplissage prévu · ' + Math.round(p.remplissage * 100) + ' %',
              'Vidage · jour ' + (Number(p.jour) + 1) + ' du cycle', p.nouveau ? 'Nouveau point' : 'Point du plan']
            break
          case 'plan-sites':
            titre = p.nom
            lignes = ['Site logistique du plan']
            break
          default:
            titre = 'Besoin non servi'
            lignes = [p.raison, p.detail]
        }
        const contenu = document.createElement('div')
        for (const [i, texte] of [titre, ...lignes].entries()) {
          const el = document.createElement(i ? 'p' : 'h3')
          el.textContent = texte
          contenu.append(el)
        }
        fiche = new maplibregl.Popup({ maxWidth: '280px' }).setLngLat(e.lngLat).setDOMContent(contenu).addTo(m)
      })
      for (const couche of cibles) {
        m.on('mouseenter', couche, () => { m.getCanvas().style.cursor = clic.current ? 'crosshair' : 'pointer' })
        m.on('mouseleave', couche, () => { m.getCanvas().style.cursor = clic.current ? 'crosshair' : '' })
      }
      prete.current = true
      appliquer(m, donnees.current)
      surCartePrete?.(m)
      // Développement uniquement : l'enregistrement automatique de la vidéo cadre la carte sur un dossier.
      if (import.meta.env.DEV) (window as unknown as { __carteOuaga?: CarteML }).__carteOuaga = m
    })
    const taille = new ResizeObserver(() => m.resize())
    taille.observe(conteneur.current)
    carte.current = m
    return () => { taille.disconnect(); window.clearTimeout(minuterie); prete.current = false; carte.current = null; surCartePrete?.(null); m.remove() }
  }, [surCartePrete])

  useEffect(() => {
    version.current++
    if (carte.current && prete.current) appliquer(carte.current, { arrondissements, signalements, plan, jour, couches, evenements, thermique })
  }, [arrondissements, signalements, plan, jour, couches, evenements, thermique])

  useEffect(() => {
    const canvas = carte.current?.getCanvas()
    if (canvas) canvas.style.cursor = surClic ? 'crosshair' : ''
  }, [surClic])

  return <><div ref={conteneur} className="carte" aria-label="Carte de Ouagadougou" />
    {(indisponible || fondLocal) && <p className="map-error" role="status">{indisponible
      ? 'La carte nécessite WebGL. Les données restent accessibles dans la file et les rapports.'
      : fondLocal === 'actif' ? 'Fond OSM local' : fondLocal === 'erreur' ? 'Fond routier indisponible' : 'Chargement du fond local…'}</p>}</>
}

function appliquer(m: CarteML, d: Props) {
  const fixer = (id: string, data: FeatureCollection) => (m.getSource(id) as GeoJSONSource | undefined)?.setData(data)
  fixer('arrondissements', d.arrondissements ?? VIDE)
  fixer('evenements', d.evenements ?? VIDE)
  fixer('signalements', d.thermique ? VIDE : d.signalements ?? VIDE)
  fixer('densite', d.thermique ? d.signalements ?? VIDE : VIDE)
  m.setLayoutProperty('densite', 'visibility', d.thermique ? 'visible' : 'none')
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
    features: jour.tournees.map(t => ({ type: 'Feature', geometry: { type: 'LineString', coordinates: t.geometrie },
      properties: { camion: t.camion, voyages: t.voyages, charge_t: t.charge_t, km: t.km, duree_h: t.duree_h,
        cout_fcfa: t.cout_fcfa, couleur: couleurCamion(t.camion) } })),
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
