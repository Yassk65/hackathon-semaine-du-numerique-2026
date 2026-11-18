import { useMemo, useRef, useState } from 'react'
import type { FeatureCollection } from 'geojson'
import { api, apiEvenements, type ParametresBase, type Plan, type Signalements } from './api'
import { Carte, COULEURS_STATUT, type CouchesPlan } from './Carte'
import { type Evenements, geometries, nombreEvenements, surcharges } from './evenements'
import { type ModeCarte, PanneauEvenements } from './PanneauEvenements'
import { PanneauIA } from './PanneauIA'
import { PanneauPlan } from './PanneauPlan'
import { Icon, lib, nombre } from './ui'
import type { Map as CarteML } from 'maplibre-gl'
import { LectureTournee } from './LectureTournee'

interface Props {
  base: ParametresBase | null
  evts: Evenements
  setEvts: React.Dispatch<React.SetStateAction<Evenements>>
  zones?: FeatureCollection
  signalements?: Signalements
  scenarios: string[]
  scenario: string
  choisir: (value: string) => void
  recharger: () => void
  plan: Plan | null
  surNouveauPlan: (plan: Plan) => void
}
export function CarteOperationnelle({ base, evts, setEvts, zones, signalements, scenarios, scenario, choisir, recharger, plan, surNouveauPlan }: Props) {
  const [jour, setJour] = useState(0)
  const [carte, setCarte] = useState<CarteML | null>(null)
  const [camion, choisirCamion] = useState('')
  const jourActif = plan?.jours.find(j => j.jour === jour) ?? plan?.jours[0]
  const tournees = jourActif?.tournees.filter(t => t.geometrie.length >= 2) ?? []
  const tournee = tournees.find(t => t.camion === camion) ?? tournees[0]
  const [mode, setMode] = useState<ModeCarte>('aucun')
  const [messageEvt, setMessageEvt] = useState('')
  const surch = useMemo(() => surcharges(evts, base), [evts, base])
  const geo = useMemo(() => geometries(evts), [evts])
  const nEvts = nombreEvenements(evts, base)
  const enAttente = nEvts > 0 && (!plan || plan.scenario !== scenario
    || JSON.stringify(plan.surcharges ?? {}) !== JSON.stringify(surch))
  async function cliquer(lon: number, lat: number) {
    if (mode === 'quartier') {
      setEvts(e => ({ ...e, brouillon: [...e.brouillon, [lon, lat]] }))
      return
    }
    try {
      const t = await apiEvenements.troncon(lon, lat)
      setEvts(e => e.routes.some(r => r.way_id === t.way_id)
        ? { ...e, routes: e.routes.filter(r => r.way_id !== t.way_id) }
        : { ...e, routes: [...e.routes, t] })
      setMessageEvt(`Voie ${t.way_id} (${Math.round(t.longueur_m)} m) ajoutée ou retirée des routes fermées.`)
    } catch (err) {
      setMessageEvt(err instanceof Error ? err.message : String(err))
    }
  }
  const [couches, setCouches] = useState<CouchesPlan>({ points: true, tournees: true, nonServis: true })
  const [points, setPoints] = useState(true)
  const [limites, setLimites] = useState(true)
  const [ouvert, setOuvert] = useState(() => !window.matchMedia('(max-width: 740px)').matches)
  const [bilan, setBilan] = useState('')
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const features = signalements?.features
  const synthetique = zones?.features.some(f => f.properties?.origine === 'synthetique')
  async function importer(fichier: File) {
    setBusy(true)
    setBilan('')
    try {
      const r = await api.importer(fichier)
      setBilan(r.lisible ? [r.source, r.total + ' éléments', ...Object.entries(r.bilan ?? {}).map(([k,v]) => lib(k) + ' · ' + v)].join(' — ') : 'Fichier refusé · ' + r.message)
      recharger()
    } catch (e) { setBilan('Échec de l’import · ' + String(e)) }
    finally { setBusy(false) }
  }
  return <><div className="map-workspace">
    <Carte arrondissements={limites ? zones ?? null : null} signalements={points ? signalements ?? null : null}
      surCartePrete={setCarte} surCamion={choisirCamion} plan={plan} jour={jour} couches={couches} evenements={geo} surClic={mode === 'aucun' ? null : (lon, lat) => void cliquer(lon, lat)} />
    {mode !== 'aucun' && <p className="mode-carte" role="status">{mode === 'route'
      ? 'Mode « route fermée » : cliquez sur une voie (un second clic la rouvre).'
      : 'Mode « nouveau quartier » : cliquez les sommets, puis « Ajouter le quartier ».'}</p>}
    <section className="map-panel panel">
      <div className="between"><h1>Carte opérationnelle</h1><button className="icon-button" aria-expanded={ouvert} aria-label={ouvert ? 'Réduire le panneau' : 'Afficher le panneau'} onClick={() => setOuvert(!ouvert)}><Icon name="layers" /></button></div>
      {ouvert && <>
        <div className="legend">{Object.entries(COULEURS_STATUT).map(([s,c]) => <span key={s}><i style={{ background: c }} />{lib(s)}</span>)}<span><i className="ring" />Contour synthétique</span></div>
        <section className="layer-list"><h2>Couches</h2>
          <label><input type="checkbox" checked={points} onChange={e => setPoints(e.target.checked)} />Signalements</label>
          <label><input type="checkbox" checked={limites} onChange={e => setLimites(e.target.checked)} />Limites des arrondissements</label>
          {synthetique && <small>Limites synthétiques à vérifier sur le terrain.</small>}
        </section>
        <div className="map-metrics"><strong>Indicateurs des signalements</strong><div><span><b>{features ? nombre(features.length) : '—'}</b> signalés</span><span><b>{features ? nombre(features.filter(f => f.properties.statut === 'confirme').length) : '—'}</b> confirmés</span></div></div>
        <input ref={input} type="file" hidden accept=".geojson,.json,application/geo+json" onChange={e => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void importer(f) }} />
        <button className="primary wide" disabled={busy} onClick={() => input.current?.click()}><Icon name="upload" />{busy ? 'Import en cours…' : 'Importer un GeoJSON'}</button>
        {bilan && <p className="notice" role="status">{bilan}</p>}
        <PanneauEvenements base={base} evenements={evts} changer={setEvts} mode={mode} choisirMode={setMode}
          message={messageEvt} enAttente={enAttente} />
        <PanneauPlan plan={plan} scenario={scenario} surcharges={surch} nbEvenements={nEvts} evenementsEnAttente={enAttente}
          surNouveauPlan={p => { setJour(0); setMode('aucun'); surNouveauPlan(p) }} jour={jour}
          choisirJour={setJour} couches={couches} changerCouches={setCouches} />
        <PanneauIA plan={plan} surNouveauPlan={p => { setJour(0); surNouveauPlan(p) }} />
      </>}
    </section>
    <div className="map-tools panel" aria-label="Scénarios et paramètres">
      {([['reference', 'carte', 'Référence'], ['panne_camions', 'camion', 'Panne de camion'], ['saison_pluies','pluie','Saison des pluies'], ['crise_jury', 'zone', 'Crise combinée']] as const).filter(([id]) => scenarios.includes(id)).map(([id,icon,label]) =>
        <button key={id} className={scenario === id ? 'active' : ''} aria-pressed={scenario === id} onClick={() => choisir(id)}><Icon name={icon} />{label}</button>)}
      <a className="button primary" href="#scenarios"><Icon name="scenarios" />Paramètres du scénario</a>
    </div>
  </div>
  {plan && <section className="lecture-plan" aria-label="Lecture des tournées planifiées">
    <header><strong>Tournées planifiées</strong><small>Plan n°{plan.id} · {lib(plan.scenario)}</small>
      <select aria-label="Jour de la tournée" value={jourActif?.jour ?? 0} onChange={e => setJour(Number(e.target.value))}>
        {plan.jours.map(j => <option key={j.jour} value={j.jour}>Jour {j.jour + 1} · {j.tournees.length} camions</option>)}</select>
      {!!tournees.length && <select aria-label="Camion à suivre" value={tournee.camion} onChange={e => choisirCamion(e.target.value)}>
        {tournees.map(t => <option key={t.camion} value={t.camion}>{lib(t.camion)}</option>)}</select>}
    </header>
    {!tournee ? <p>Aucun trajet disponible pour ce jour.</p> : !couches.tournees ?
      <button onClick={() => setCouches({ ...couches, tournees: true })}>Afficher les tournées</button> :
      carte && mode === 'aucun' && <LectureTournee key={plan.id + '/' + jourActif?.jour + '/' + tournee.camion}
        carte={carte} tournee={tournee}/>}
  </section>}</>
}
