import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { LngLatBounds, Marker, type Map as CarteML } from 'maplibre-gl'
import type { TourneePlan } from './api'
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

function horloge(min: number) {
  const entier = Math.floor(min)
  return Math.floor(entier / 60) + ' h ' + String(entier % 60).padStart(2,'0')
}

export function LectureTournee({ carte, tournee: t }: { carte: CarteML; tournee: TourneePlan }) {
  const { longueurs, positions } = useMemo(() => preparer(t), [t])
  const fin = Math.max(1,t.arrets.at(-1)?.arrivee_min ?? t.duree_h*60)
  const [minute, deplacer] = useState(0)
  const [lecture, lire] = useState(() => !window.matchMedia('(prefers-reduced-motion: reduce)').matches)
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
      carte.addLayer({ id:'tournee-halo',type:'line',source:'tournee-active',paint:{'line-color':'#fff','line-width':8} },'sig')
      carte.addLayer({ id:'tournee-active',type:'line',source:'tournee-active',paint:{'line-color':'#125535','line-width':4} },'sig')
      carte.addSource('arrets-actifs',{ type:'geojson', data:{type:'FeatureCollection',features:t.arrets.map((a,i) => ({
        type:'Feature',geometry:{type:'Point',coordinates:[a.lon,a.lat]},properties:{numero:String(i+1)}
      }))} })
      carte.addLayer({id:'arrets-actifs',type:'circle',source:'arrets-actifs',paint:{'circle-radius':9,'circle-color':'#14532d','circle-stroke-color':'white','circle-stroke-width':2}})
      carte.addLayer({id:'numeros-arrets',type:'symbol',source:'arrets-actifs',layout:{'text-field':['get','numero'],'text-size':11},paint:{'text-color':'white'}})
    }
    installer()
    if (!installe) carte.on('styledata', installer)
    const observer = new ResizeObserver(() => carte.resize())
    observer.observe(carte.getContainer())
    return () => {
      carte.off('styledata', installer)
      observer.disconnect()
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
    const largeur = carte.getContainer().clientWidth
    carte.fitBounds(limites,{ padding:{top:65,right:45,bottom:80,left:largeur>800 ? 390 : 40},maxZoom:15,duration:350 })
  }
  return <div className="lecture-commandes">
    {createPortal(<Icon name="camion"/>,icone)}
    <button className="primary" onClick={() => { if (minute >= fin) deplacer(0); lire(!lecture) }}>
      {lecture ? 'Pause' : minute >= fin ? 'Rejouer' : 'Lire la tournée'}</button>
    <div className="lecture-temps"><label>Temps simulé · {horloge(minute)} / {horloge(fin)}
      <input type="range" aria-label="Temps simulé de la tournée" min={0} max={fin} step="any" value={minute}
        onChange={e => { lire(false); deplacer(Number(e.target.value)) }}/></label>
      <small>{minute >= fin ? 'Tournée terminée' : 'Prochain arrêt · ' + (t.arrets[prochain]?.nom ?? 'Fin du trajet')} · {nombre(t.km)} km au total</small></div>
    {t.arrets.length > 0 && <select aria-label="Aller à un arrêt" value={Math.max(0,dernier)} onChange={e => {
      const a = t.arrets[Number(e.target.value)]
      lire(false); deplacer(a.arrivee_min); carte.easeTo({ center:[a.lon,a.lat],duration:350 })
    }}>{t.arrets.map((a,i) => <option key={i} value={i}>{i+1}. {a.nom} · {horloge(a.arrivee_min)}</option>)}</select>}
    <button onClick={cadrer}>Cadrer le trajet</button>
  </div>
}
