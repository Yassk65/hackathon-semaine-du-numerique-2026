import { useRef, useState } from 'react'
import type { FeatureCollection } from 'geojson'
import { api, type Plan, type Signalements } from './api'
import { Carte, COULEURS_STATUT, type CouchesPlan } from './Carte'
import { PanneauIA } from './PanneauIA'
import { PanneauPlan } from './PanneauPlan'
import { Icon, lib, nombre } from './ui'

interface Props {
  zones?: FeatureCollection
  signalements?: Signalements
  scenarios: string[]
  scenario: string
  choisir: (value: string) => void
  recharger: () => void
  plan: Plan | null
  surNouveauPlan: (plan: Plan) => void
}
export function CarteOperationnelle({ zones, signalements, scenarios, scenario, choisir, recharger, plan, surNouveauPlan }: Props) {
  const [jour, setJour] = useState(0)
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
  return <div className="map-workspace">
    <Carte arrondissements={limites ? zones ?? null : null} signalements={points ? signalements ?? null : null}
      plan={plan} jour={jour} couches={couches} />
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
        <PanneauPlan plan={plan} scenario={scenario} surNouveauPlan={p => { setJour(0); surNouveauPlan(p) }} jour={jour}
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
}
