import { useMemo, useState } from 'react'
import type { FeatureCollection, Geometry, Position } from 'geojson'
import type { Plan, Signalements } from './api'
import { PlanArrondissement } from './PlanArrondissement'
import { Badge, Icon, lib, nombre } from './ui'

function dansAnneau([x,y]: Position, anneau: Position[]) {
  let dedans = false
  for (let i = 0, j = anneau.length - 1; i < anneau.length; j = i++) {
    const [ax, ay] = anneau[i], [bx, by] = anneau[j]
    if ((ay > y) !== (by > y) && x < (bx-ax)*(y-ay)/(by-ay)+ax) dedans = !dedans
  }
  return dedans
}
function contient(g: Geometry, p: Position) {
  const polygons = g.type === 'MultiPolygon' ? g.coordinates : g.type === 'Polygon' ? [g.coordinates] : []
  return polygons.some(([outer,...holes]) => dansAnneau(p,outer) && !holes.some(h => dansAnneau(p,h)))
}
function totaux(nom: string, origine: string) {
  return { nom, origine, total: 0, confirme: 0, attente: 0, volume: 0 }
}
export function Rapports({ zones, signalements, scenario, plan }: { zones: FeatureCollection; signalements: Signalements; scenario: string; plan: Plan | null }) {
  // Arrondissement du plan détaillé par défaut : Baskuy (paramètre zone.arrondissement_defaut).
  const [filtre, setFiltre] = useState(() => {
    const i = zones.features.findIndex(z => z.properties?.nom === 'Baskuy')
    return i >= 0 ? String(i) : ''
  })
  const lignes = useMemo(() => {
    const result = zones.features.map((z,i) => totaux(String(z.properties?.nom || z.properties?.name || 'Zone ' + (i+1)), String(z.properties?.origine ?? '')))
    const hors = totaux('Hors zone identifiée', '')
    for (const f of signalements.features) {
      const index = zones.features.findIndex(z => contient(z.geometry,f.geometry.coordinates))
      const r = result[index] ?? hors
      r.total++
      if (f.properties.statut === 'confirme') { r.confirme++; r.volume += f.properties.volume_m3 }
      if (f.properties.statut === 'a_verifier') r.attente++
    }
    return hors.total ? [...result,hors] : result
  }, [zones, signalements])
  const rows = lignes.filter((_,i) => !filtre || String(i) === filtre)
  const sum = (key: 'total'|'confirme'|'attente'|'volume') => rows.reduce((a,r) => a+r[key],0)
  const maximum = Math.max(1,...rows.map(r => r.total))
  return <div className="page reports"><header className="report-head"><div><h1>Suivi des statistiques et rapports</h1><p>Signalements, volumes confirmés et bilans par arrondissement.</p></div>
    <div className="actions no-print"><select value={filtre} aria-label="Arrondissement du rapport" onChange={e => setFiltre(e.target.value)}><option value="">Tous les arrondissements</option>{lignes.map((r,i) => <option key={i} value={String(i)}>{r.nom}</option>)}</select><button className="primary" onClick={() => window.print()}><Icon name="rapports" />Générer un rapport A4</button></div></header>
    <p className="print-only">{filtre ? lignes[Number(filtre)]?.nom : 'Tous les arrondissements'} · {new Date().toLocaleDateString('fr-FR')}</p>
    <section className="kpis">{([['Signalements reçus','total','Tous statuts'],['Signalements confirmés','confirme','Validation de la brigade'],['À vérifier','attente','En attente dans la file Laabal'],['Volume confirmé','volume','Volume déclaré des dépôts confirmés']] as const).map(([label,key,sub]) => <article className="panel" key={key}><h2>{label}</h2><b>{nombre(sum(key))}{key === 'volume' && ' m³'}</b><small>{sub}</small></article>)}</section>
    <div className="split"><section className="panel padded"><h2>Signalements par arrondissement</h2><p>Répartition des dossiers reçus et confirmés</p><div className="chart-key"><i/>Reçus <i/>Confirmés</div>
      <div className="chart">{rows.map(r => <div className="chart-row" key={r.nom}><span>{r.nom}</span><div><i style={{width: 100*r.total/maximum+'%'}}/><i style={{width: 100*r.confirme/maximum+'%'}}/></div><b>{r.total}</b></div>)}</div></section>
      <section className="panel padded"><h2>Contrôles de cohérence</h2><ul className="checks"><li><strong>Origine des observations</strong>{['terrain','synthetique','estimee'].map(o => <span key={o}><Badge value={o}/> {signalements.features.filter(f => f.properties.origine === o).length}</span>)}<small>Ensemble de la commune</small></li>
      <li><strong>Limites administratives</strong>{rows.some(r => r.origine === 'synthetique') ? 'Des limites synthétiques sont utilisées dans ce bilan.' : 'Découpage fourni par l’API.'}</li><li><strong>Scénario actif</strong>{lib(scenario)}<small>Les observations sont communes aux scénarios. Les indicateurs de collecte attendent un plan calculé.</small></li></ul></section></div>
    <section className="panel"><div className="panel-head"><h2>Par arrondissement</h2><small>Signalements consolidés</small></div><div className="table-scroll"><table><thead><tr><th>Arrondissement</th><th>Reçus</th><th>Confirmés</th><th>À vérifier</th><th>Volume confirmé</th></tr></thead><tbody>{rows.map(r => <tr key={r.nom}><td>{r.nom} {r.origine && <Badge value={r.origine}/>}</td><td>{r.total}</td><td>{r.confirme}</td><td>{r.attente}</td><td>{nombre(r.volume)} m³</td></tr>)}</tbody></table></div></section>
      <PlanArrondissement plan={plan} zone={filtre && zones.features[Number(filtre)] ? zones.features[Number(filtre)] : null}
      nom={filtre ? lignes[Number(filtre)]?.nom ?? null : null} />
  </div>
}
