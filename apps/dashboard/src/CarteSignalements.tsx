import { useEffect, useMemo, useRef, useState } from 'react'
import { LngLatBounds, Marker, type Map as CarteML } from 'maplibre-gl'
import type { FeatureCollection } from 'geojson'
import { Carte, type GroupeCarte } from './Carte'
import { FicheSignalement } from './FicheSignalement'
import type { Plan, Signalements, Statut } from './api'
import { chaleur, palette } from './couchesCarte'
import { nomZone, secteurDe } from './secteurs'
import { Icon, lib, nombre } from './ui'

const filtres = { actifs: 'En cours', attente: 'À vérifier', confirmes: 'Confirmés', archives: 'Archivés' } as const
type Filtre = keyof typeof filtres
const archive = (s: Statut) => s === 'rejete' || s === 'fusionne'
function accepte(f: Filtre, s: Statut) {
  if (f === 'actifs') return !archive(s)
  if (f === 'archives') return archive(s)
  return f === 'confirmes' ? s === 'confirme' : s === 'a_verifier' || s === 'recu'
}
const taillePage = 8
export function CarteSignalements({ zones, signalements, plan }: {
  zones?: FeatureCollection; signalements?: Signalements; plan: Plan | null
}) {
  const [secteur, setSecteur] = useState('')
  const [filtre, setFiltre] = useState<Filtre>('actifs')
  const [densite, setDensite] = useState(false)
  const [groupe, setGroupe] = useState<GroupeCarte | null>(null)
  const [ids, setIds] = useState<string[]>([])
  const [page, setPage] = useState(0)
  const [carte, setCarte] = useState<CarteML | null>(null)
  const registre = useRef<HTMLElement>(null)
  const [recherche, setRecherche] = useState('')
  const [listeOuverte, setListeOuverte] = useState(false)
  // Lien direct depuis la file Laabal : #carte/<identifiant> ouvre la carte centrée sur le dossier.
  useEffect(() => {
    const lire = () => {
      const [ancre, id] = window.location.hash.split('/')
      if (ancre === '#carte' && id) { setSecteur(''); setFiltre('actifs'); setRecherche(''); setGroupe(null); setIds([decodeURIComponent(id)]) }
    }
    lire()
    window.addEventListener('hashchange', lire)
    return () => window.removeEventListener('hashchange', lire)
  }, [])
  const catalogue = useMemo(() => (signalements?.features ?? []).map(f => ({
    f, zone: secteurDe(zones, f.geometry.coordinates[0], f.geometry.coordinates[1]),
  })).sort((a,b) => Number(b.f.properties.origine === 'terrain') - Number(a.f.properties.origine === 'terrain')
    || (b.f.properties.score_priorite ?? 0) - (a.f.properties.score_priorite ?? 0)), [signalements,zones])
  const locaux = useMemo(() => {
    const q = recherche.trim().toLowerCase()
    return catalogue.filter(d => (!secteur || d.zone === secteur) && (!q || [d.f.properties.id, d.zone, lib(d.f.properties.type_depot),
      lib(d.f.properties.statut), lib(d.f.properties.volume), lib(d.f.properties.origine)].some(v => String(v ?? '').toLowerCase().includes(q))))
  }, [catalogue,secteur,recherche])
  const lignes = useMemo(() => locaux.filter(d => accepte(filtre, d.f.properties.statut)), [locaux,filtre])
  const geo = useMemo(() => ({ type:'FeatureCollection' as const, features:lignes.map(d => d.f) }), [lignes])
  const membres = useMemo(() => new Set(groupe?.ids), [groupe])
  const liste = groupe ? lignes.filter(d => membres.has(d.f.properties.id)) : lignes
  const index = Math.min(page, Math.max(0, Math.ceil(liste.length / taillePage) - 1))
  const voisins = ids.flatMap(id => lignes.find(d => d.f.properties.id === id) ?? catalogue.find(d => d.f.properties.id === id) ?? [])
  const listeVisible = listeOuverte || !!ids.length || !!groupe
  const selection = voisins[0]
  const zone = zones?.features.find(f => nomZone(f) === secteur)
  const contours = useMemo(() => zone ? {type:'FeatureCollection' as const,features:[zone]} :
    zones && {...zones,features:zones.features.filter(f => f.properties?.origine !== 'synthetique')}, [zone,zones])
  const terrain = lignes.filter(d => d.f.properties.origine === 'terrain').length
  const demonstration = lignes.filter(d => d.f.properties.origine === 'synthetique').length
  function effacer() { setIds([]); setGroupe(null); setPage(0) }
  useEffect(() => {
    if (!carte) return
    const g = zone?.geometry
    const b = new LngLatBounds()
    const polygones = g?.type === 'MultiPolygon' ? g.coordinates : g?.type === 'Polygon' ? [g.coordinates] : []
    for (const polygone of polygones) for (const p of polygone[0]) b.extend([p[0],p[1]])
    if (!b.isEmpty()) carte.fitBounds(b, {padding:32, maxZoom:15, duration:0})
    else carte.jumpTo({center:[-1.5197,12.3714],zoom:11.5})
  }, [zone,carte])
  useEffect(() => {
    if (!carte || !selection) return
    const [lng,lat] = selection.f.geometry.coordinates
    const cercle = document.createElement('span')
    cercle.className = 'terrain-selection'
    const marque = new Marker({element:cercle}).setLngLat([lng,lat]).addTo(carte)
    carte.jumpTo({center:[lng,lat],zoom:Math.max(15,carte.getZoom())})
    return () => { marque.remove() }
  }, [carte,selection])
  function montrerRegistre() {
    if (window.matchMedia('(max-width: 900px)').matches) registre.current?.scrollIntoView({block:'start'})
  }
  return <section className="terrain-page">
    <header className="workspace-title"><div><h1>Carte des dépôts</h1><p>Sélectionnez un dépôt sur la carte pour consulter son dossier.</p></div></header>
    <div className="terrain-filtres"><label>Arrondissement<select aria-label="Arrondissement" value={secteur} onChange={e => { setSecteur(e.target.value); effacer() }}>
      <option value="">Toute la commune</option>{zones?.features.map(f => <option key={nomZone(f)}>{nomZone(f)}</option>)}</select></label>
      <label className="terrain-recherche">Rechercher<input type="search" aria-label="Rechercher un dossier" placeholder="Identifiant, type, zone, statut…"
        value={recherche} onChange={e => { setRecherche(e.target.value); effacer() }}/></label>
      <div className="terrain-statuts" role="group" aria-label="Filtrer les dossiers par statut">{(Object.keys(filtres) as Filtre[]).map(k =>
        <button key={k} aria-pressed={k === filtre} onClick={() => { setFiltre(k); effacer() }}>{filtres[k]} <b>{signalements ? nombre(locaux.filter(d => accepte(k,d.f.properties.statut)).length) : '…'}</b></button>)}</div>
    </div>
    <div className={'terrain-espace' + (listeVisible ? '' : ' sans-liste')}><div className="terrain-geo">
      <div className="terrain-barre"><strong><Icon name="carte"/>{secteur || 'Ouagadougou'}</strong><div className="terrain-actions">
        <button aria-expanded={listeVisible} onClick={() => { if (listeVisible) { setListeOuverte(false); effacer() } else setListeOuverte(true) }}>
          {listeVisible ? 'Masquer la liste' : `Afficher la liste (${signalements ? nombre(lignes.length) : '…'})`}</button>
        <div className="mode-affichage">
        <button aria-pressed={!densite} onClick={() => setDensite(false)}>Points</button>
        <button aria-pressed={densite} onClick={() => { setDensite(true); effacer() }}>Densité</button></div></div></div>
      <div className="terrain-carte"><Carte arrondissements={contours ?? null}
        signalements={geo} thermique={densite} surCartePrete={setCarte} surGroupe={g => { setIds([]); setGroupe(g); setPage(0); montrerRegistre() }}
        surSignalement={val => { setIds(val); setGroupe(null); if (val.length) montrerRegistre() }}/></div>
      <div className="terrain-legende">{densite ? <><span>Densité des signalements</span><span>Faible <i className="gradient" style={{background:'linear-gradient(90deg,' + chaleur.join(',') + ')'}}/> Forte</span></>
        : <>{filtre !== 'archives' && filtre !== 'confirmes' && <span><i style={{background:palette.signalement}}/>À vérifier</span>}
        {filtre !== 'archives' && filtre !== 'attente' && <span><i style={{background:palette.depotoir}}/>Confirmé</span>}
        {filtre === 'archives' && <span><i style={{background:palette.archive}}/>Archivé</span>}<span><b>3</b>Nombre de dossiers groupés</span></>}</div>
    </div>
    {listeVisible && <section ref={registre} className="terrain-registre" aria-label="Dossiers de la carte">
      {selection ? <FicheSignalement key={selection.f.properties.id} dossier={selection.f.properties} secteur={selection.zone} plan={plan}
        voisins={voisins.map(d => d.f.properties)} file={catalogue.map(d => d.f.properties).filter(d => d.statut === 'a_verifier')}
        choisir={id => setIds([id,...ids.filter(s => s !== id)])}
        fermer={() => { setIds([]); if (window.location.hash.startsWith('#carte/')) history.replaceState(null, '', '#carte') }}/> : <>
        <header><h2>{groupe ? 'Dossiers du groupe' : 'Dossiers affichés'} <span>{signalements ? nombre(liste.length) : '…'}</span></h2>
          {groupe ? <div className="actions"><button onClick={() => { carte?.easeTo({center:groupe.centre,zoom:groupe.zoom}); effacer() }}>Agrandir la zone</button>
            <button onClick={effacer}>Toute la liste</button></div> : <p>Relevés de terrain en premier, puis par priorité.</p>}</header>
        {!signalements ? <p className="empty">En attente des données…</p> : !liste.length ? <p className="empty">Aucun dossier pour cette sélection.</p> :
          <ul className="terrain-liste">{liste.slice(index*taillePage,(index+1)*taillePage).map(({f,zone:nom}) => {
            const d = f.properties
            return <li key={d.id}><button onClick={() => setIds([d.id])}><strong>{lib(d.type_depot)}</strong>
              <span>{nom} · {nombre(d.volume_m3)} m³</span><small><i style={{background:d.statut === 'confirme' ? palette.depotoir : archive(d.statut) ? palette.archive : palette.signalement}}/>{lib(d.statut)} · {d.id.slice(0,8)}</small></button></li>
          })}</ul>}
        {liste.length > taillePage && <div className="terrain-pages"><button disabled={!index} aria-label="Page précédente" onClick={() => setPage(index-1)}>←</button>
          <span>Page {index+1} sur {Math.ceil(liste.length/taillePage)}</span><button disabled={(index+1)*taillePage >= liste.length} aria-label="Page suivante" onClick={() => setPage(index+1)}>→</button></div>}
      </>}
    </section>}</div>
    <footer className="terrain-source"><small>{signalements && ['Relevés de terrain · '+nombre(terrain),'Données de démonstration · '+nombre(demonstration),
      ...(lignes.length > terrain+demonstration ? ['Estimés · '+nombre(lignes.length-terrain-demonstration)] : [])].join('　')}</small>
      {zone?.properties?.origine === 'synthetique' && <small>Les limites de ce secteur sont simulées.</small>}
    </footer>
  </section>
}
