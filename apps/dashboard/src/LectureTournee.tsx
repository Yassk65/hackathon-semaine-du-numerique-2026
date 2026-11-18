import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { LngLatBounds, Marker, type Map as CarteML } from 'maplibre-gl'
import type { TourneePlan } from './api'
import { couleurCamion } from './Carte'
import { Icon, nombre } from './ui'

// Associer les arrêts successifs au tracé routier, même si le camion repasse par le garage.
function preparer(t: TourneePlan) {
  const cos = Math.cos(t.geometrie[0][1] * Math.PI / 180)
  const distance = (a: number[], b: number[]) => Math.hypot((a[0]-b[0])*cos, a[1]-b[1])
  const longueurs = [0]
  for (let i = 1; i < t.geometrie.length; i++)
    longueurs.push(longueurs[i-1] + distance(t.geometrie[i-1], t.geometrie[i]))
  let precedent = 0
  const positions = t.arrets.map((a,i) => {
    let meilleur = precedent
    let minimum = Infinity
    for (let j = precedent; j < t.geometrie.length; j++) {
      const ecart = distance(t.geometrie[j], [a.lon,a.lat])
      if (ecart < minimum) { minimum = ecart; meilleur = j }
    }
    precedent = i === t.arrets.length-1 ? t.geometrie.length-1 : meilleur
    return longueurs[precedent]
  })
  return { longueurs, positions }
}

/** Position (lon, lat) d'une tournée à la minute donnée : interpolation entre arrêts, puis le long du tracé. */
function positionA(t: TourneePlan, prep: ReturnType<typeof preparer>, minute: number, fin: number): [number, number] {
  const { longueurs, positions } = prep
  const dernier = t.arrets.findLastIndex(a => a.arrivee_min <= minute)
  const prochain = Math.min(dernier + 1, t.arrets.length - 1)
  const depart = t.arrets[dernier]?.arrivee_min ?? 0
  const arrivee = t.arrets[prochain]?.arrivee_min ?? fin
  const fraction = Math.min(1, Math.max(0, (minute - depart) / Math.max(0.001, arrivee - depart)))
  const debut = positions[dernier] ?? 0
  const parcouru = t.arrets.length ? debut + fraction * ((positions[prochain] ?? debut) - debut) : longueurs.at(-1)! * Math.min(minute / fin, 1)
  let bas = 0, haut = longueurs.length - 1
  while (haut - bas > 1) {
    const milieu = Math.floor((haut + bas) / 2)
    if (longueurs[milieu] <= parcouru) bas = milieu
    else haut = milieu
  }
  const a = t.geometrie[bas], b = t.geometrie[haut]
  const f = Math.min(1, Math.max(0, (parcouru - longueurs[bas]) / Math.max(1e-12, longueurs[haut] - longueurs[bas])))
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f]
}

/** Lecture simultanée de toutes les tournées du jour : une horloge commune, un marqueur coloré par camion. */
export function LectureFlotte({ carte, tournees }: { carte: CarteML; tournees: TourneePlan[] }) {
  const preps = useMemo(() => tournees.map(preparer), [tournees])
  const fins = useMemo(() => tournees.map(t => Math.max(1, t.arrets.at(-1)?.arrivee_min ?? t.duree_h * 60)), [tournees])
  const finJour = Math.max(1, ...fins)
  const [minute, deplacer] = useState(0)
  const [lecture, lire] = useState(false)
  const marqueurs = useRef<Marker[]>([])

  useEffect(() => {
    marqueurs.current = tournees.map(t => {
      const el = document.createElement('div')
      el.className = 'camion-anime camion-flotte'
      el.style.background = couleurCamion(t.camion)
      el.title = t.camion
      el.setAttribute('role', 'img')
      el.setAttribute('aria-label', 'Position simulée de ' + t.camion)
      el.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"'
        + ' stroke-linecap="round" stroke-linejoin="round"><path d="M2 6h12v11H2z M14 10h4l4 4v3h-8 M8 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0'
        + ' M20 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0"/></svg>'
      return new Marker({ element: el }).setLngLat(t.geometrie[0]).addTo(carte)
    })
    return () => { for (const m of marqueurs.current) m.remove(); marqueurs.current = [] }
  }, [carte, tournees])

  useEffect(() => {
    tournees.forEach((t, i) => {
      marqueurs.current[i]?.setLngLat(positionA(t, preps[i], Math.min(minute, fins[i]), fins[i]))
      marqueurs.current[i]?.getElement().classList.toggle('termine', minute >= fins[i])
    })
  }, [minute, tournees, preps, fins])

  useEffect(() => {
    if (!lecture) return
    let avant = performance.now()
    const timer = window.setInterval(() => {
      const maintenant = performance.now()
      const delta = Math.min(maintenant - avant, 250)
      avant = maintenant
      if (!document.hidden) deplacer(m => Math.min(finJour, m + finJour * delta / 60000))
    }, 50)
    return () => window.clearInterval(timer)
  }, [lecture, finJour])
  useEffect(() => { if (minute >= finJour) lire(false) }, [minute, finJour])

  const enRoute = fins.filter(f => minute > 0 && minute < f).length
  const termines = fins.filter(f => minute >= f).length
  function cadrer() {
    const limites = new LngLatBounds(tournees[0].geometrie[0], tournees[0].geometrie[0])
    for (const t of tournees) for (const p of t.geometrie) limites.extend(p)
    carte.fitBounds(limites, { padding: marges(carte), maxZoom: 14, duration: 350 })
  }
  return <><div className="lecture-commandes">
    <button className="primary" onClick={() => { if (minute >= finJour) deplacer(0); lire(!lecture) }}>
      {lecture ? 'Pause' : minute >= finJour ? 'Rejouer' : `Lire les ${tournees.length} tournées`}</button>
    <div className="lecture-temps"><label>Temps simulé · {horloge(minute)} / {horloge(finJour)}
      <input type="range" aria-label="Temps simulé de la journée" min={0} max={finJour} step="any" value={minute}
        onChange={e => { lire(false); deplacer(Number(e.target.value)) }}/></label>
      <small>{tournees.length} camions · {enRoute} en route · {termines} rentrés · {nombre(tournees.reduce((s, t) => s + t.km, 0))} km au total</small></div>
    <button onClick={cadrer}>Cadrer la flotte</button>
  </div>
  <ul className="legende-flotte">{tournees.map(t => <li key={t.camion}><i style={{ background: couleurCamion(t.camion) }} />
    {t.camion} <small>{nombre(t.km)} km · {nombre(t.charge_t)} t</small></li>)}</ul></>
}

/** Marges de cadrage proportionnées à la carte : une marge plus grande que la carte envoie MapLibre ailleurs
 *  (sur petit écran, l'ancien décalage fixe de 390 px recentrait la vue à plus de 100 km). */
function marges(carte: CarteML) {
  const { clientWidth: l, clientHeight: h } = carte.getContainer()
  const panneau = l > 900 ? Math.min(390, l * 0.35) : 0  // panneau d'options ouvert à gauche sur grand écran
  return { top: Math.round(h * 0.12), bottom: Math.round(h * 0.12), right: Math.round(l * 0.06), left: Math.round(panneau + l * 0.06) }
}

/** Libellés communs à la carte et à la liste : G = garage, D = décharge (CTVD), 1…n = arrêts de collecte. */
export function etiquettes(arrets: TourneePlan['arrets']): string[] {
  let n = 0
  return arrets.map(a => a.type === 'depot' ? 'G' : a.type === 'vidage' ? 'D' : String(++n))
}
const LIBELLE_TYPE: Record<string, string> = { depot: 'Garage', vidage: 'Décharge (CTVD)', point: 'Point de regroupement', depotoir: 'Dépotoir confirmé' }

/** Horaires de la tournée, sans dépendre de la carte (repli si la carte ne charge pas). */
export function HorairesTournee({ tournee: t, actif, aller }: { tournee: TourneePlan; actif?: number; aller?: (i: number) => void }) {
  const lib = etiquettes(t.arrets)
  return <ol className="horaires-tournee">{t.arrets.map((a, i) => <li key={i} aria-current={actif === i ? 'step' : undefined}
    className={'arret-' + a.type}><button disabled={!aller} onClick={() => aller?.(i)}>
      <b className="pastille">{lib[i]}</b><time>{horloge(a.arrivee_min)}</time>
      <span>{a.type === 'point' || a.type === 'depotoir' ? a.nom : LIBELLE_TYPE[a.type]}<small>{LIBELLE_TYPE[a.type]}</small></span>
      {a.charge_t !== undefined && <small>{nombre(a.charge_t)} t</small>}</button></li>)}</ol>
}

function horloge(min: number) {
  const entier = Math.floor(min)
  return Math.floor(entier / 60) + ' h ' + String(entier % 60).padStart(2,'0')
}

export function LectureTournee({ carte, tournee: t, agrandir }: { carte: CarteML; tournee: TourneePlan; agrandir: () => void }) {
  const { longueurs, positions } = useMemo(() => preparer(t), [t])
  const fin = Math.max(1,t.arrets.at(-1)?.arrivee_min ?? t.duree_h*60)
  const [minute, deplacer] = useState(0)
  const [lecture, lire] = useState(false)
  const [icone] = useState(() => document.createElement('div'))
  const marqueur = useRef<Marker | null>(null)
  const dernier = t.arrets.findLastIndex(a => a.arrivee_min <= minute)
  const prochain = Math.min(dernier+1, t.arrets.length-1)
  const depart = t.arrets[dernier]?.arrivee_min ?? 0
  const arrivee = t.arrets[prochain]?.arrivee_min ?? fin
  const fraction = Math.min(1, (minute-depart)/Math.max(0.001,arrivee-depart))
  const debut = positions[dernier] ?? 0
  const parcouru = t.arrets.length ? debut + fraction*((positions[prochain] ?? debut)-debut) : longueurs.at(-1)!*minute/fin

  useEffect(() => {
    icone.className = 'camion-anime'
    icone.setAttribute('role','img')
    icone.setAttribute('aria-label','Position simulée de ' + t.camion)
    marqueur.current = new Marker({ element:icone }).setLngLat(t.geometrie[0]).addTo(carte)
    // Au chargement à froid, le style (et la couche « sig » de Carte.tsx) peut ne pas être prêt :
    // ajouter des couches trop tôt lève « Style is not done loading » et fait tomber toute la page.
    let installe = false
    const installer = () => {
      if (installe || !carte.getLayer('sig')) return
      installe = true
      carte.off('styledata', installer)
      carte.addSource('tournee-active',{ type:'geojson', data:{ type:'Feature',properties:{},geometry:{type:'LineString',coordinates:t.geometrie} } })
      carte.addLayer({ id:'tournee-halo',type:'line',source:'tournee-active',paint:{'line-color':'#fff','line-width':6} },'plan-points-groupes')
      carte.addLayer({ id:'tournee-active',type:'line',source:'tournee-active',paint:{'line-color':'#125535','line-width':3} },'plan-points-groupes')
      // Garage (G), décharge (D) et arrêts numérotés : mêmes libellés que la liste des horaires.
      const libelles = etiquettes(t.arrets)
      const vus = new Set<string>()
      carte.addSource('arrets-actifs',{ type:'geojson', data:{type:'FeatureCollection',features:t.arrets.flatMap((a,i) => {
        const cle = a.type === 'point' || a.type === 'depotoir' ? 'a' + i : a.type + a.lon + a.lat  // G et D une seule fois
        if (vus.has(cle)) return []
        vus.add(cle)
        return [{ type:'Feature' as const,geometry:{type:'Point' as const,coordinates:[a.lon,a.lat]},properties:{numero:libelles[i],role:a.type} }]
      })} })
      carte.addLayer({id:'arrets-actifs',minzoom:10,type:'circle',source:'arrets-actifs',paint:{
        'circle-radius':['match',['get','role'],'depot',11,'vidage',11,8],
        'circle-color':['match',['get','role'],'depot','#1f2937','vidage','#92400e','depotoir','#b91c1c','#14532d'],
        'circle-stroke-color':'white','circle-stroke-width':2}})
      carte.addLayer({id:'numeros-arrets',minzoom:10,type:'symbol',source:'arrets-actifs',layout:{'text-field':['get','numero'],'text-size':11,'text-allow-overlap':true},paint:{'text-color':'white'}})
    }
    installer()
    if (!installe) carte.on('styledata', installer)
    return () => {
      carte.off('styledata', installer)
      marqueur.current?.remove()
      marqueur.current = null
      if (!installe || !carte.getStyle()) return
      for (const id of ['numeros-arrets','arrets-actifs','tournee-active','tournee-halo']) if (carte.getLayer(id)) carte.removeLayer(id)
      for (const id of ['arrets-actifs','tournee-active']) if (carte.getSource(id)) carte.removeSource(id)
    }
  }, [carte,t,icone])

  useEffect(() => {
    let bas = 0, haut = longueurs.length-1
    while (haut-bas > 1) {
      const milieu = Math.floor((haut+bas)/2)
      if (longueurs[milieu] <= parcouru) bas = milieu
      else haut = milieu
    }
    const a = t.geometrie[bas], b = t.geometrie[haut]
    const f = (parcouru-longueurs[bas])/Math.max(1e-12,longueurs[haut]-longueurs[bas])
    marqueur.current?.setLngLat([a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f])
  }, [parcouru,longueurs,t])

  useEffect(() => {
    if (!lecture) return
    let avant = performance.now()
    const timer = window.setInterval(() => {
      const maintenant = performance.now()
      const delta = Math.min(maintenant-avant,250)
      avant = maintenant
      if (!document.hidden) deplacer(m => Math.min(fin,m+fin*delta/45000))
    },50)
    return () => window.clearInterval(timer)
  }, [lecture,fin])
  useEffect(() => { if (minute >= fin) lire(false) }, [minute,fin])
  function cadrer() {
    const limites = new LngLatBounds(t.geometrie[0],t.geometrie[0])
    for (const p of t.geometrie) limites.extend(p)
    carte.fitBounds(limites,{ padding:marges(carte),maxZoom:15,duration:350 })
  }
  function aller(i: number) {
    const a = t.arrets[i]
    lire(false); deplacer(a.arrivee_min); carte.easeTo({ center:[a.lon,a.lat],duration:350 })
  }
  return <><div className="lecture-commandes">
    {createPortal(<Icon name="camion"/>,icone)}
    <button className="primary" onClick={() => { if (minute >= fin) deplacer(0); lire(!lecture) }}>
      {lecture ? 'Pause' : minute >= fin ? 'Rejouer' : 'Lire la tournée'}</button>
    <div className="lecture-temps"><label>Temps simulé · {horloge(minute)} / {horloge(fin)}
      <input type="range" aria-label="Temps simulé de la tournée" min={0} max={fin} step="any" value={minute}
        onChange={e => { lire(false); deplacer(Number(e.target.value)) }}/></label>
      <small>{minute >= fin ? 'Tournée terminée' : 'Prochain arrêt · ' + (t.arrets[prochain]?.nom ?? 'Fin du trajet')} · {nombre(t.km)} km au total</small></div>
    <button onClick={cadrer}>Cadrer le trajet</button>
  </div><details className="detail-tournee" open onToggle={e => { if (e.currentTarget.open) agrandir() }}>
    <summary>Horaires · {t.camion} · {t.arrets.filter(a => a.type === 'point' || a.type === 'depotoir').length} arrêts · {t.voyages} sortie(s)</summary>
    <p>{nombre(t.km)} km · {nombre(t.charge_t)} t prévues · {nombre(t.cout_fcfa)} FCFA
      {t.cout_equipage_fcfa !== undefined && <> = équipage {nombre(t.cout_equipage_fcfa)} + {nombre(t.km)} km × {nombre(t.tarif_km_fcfa ?? 0)} FCFA</>}</p>
    <HorairesTournee tournee={t} actif={dernier} aller={aller} />
  </details></>
}
