import { useCallback, useState } from 'react'
import { api, type LigneParametre } from './api'
import { Badge, date, Etat, lib, useResource } from './ui'

export function Parametres({ scenario, scenarios, comparer, revision, surcharges, children }: { scenario: string; scenarios: string[]; comparer: boolean; revision: number; surcharges: Record<string, unknown>; children: React.ReactNode }) {
  const [autre, setAutre] = useState('reference')
  const [search, setSearch] = useState('')
  const courant = useResource(scenario + revision, useCallback(() => api.inventaire(scenario), [scenario]))
  const base = useResource(autre + revision + comparer, useCallback(() => comparer ? api.inventaire(autre) : Promise.resolve([]), [autre, comparer]))
  const valeurs = new Map(base.data?.map(r => [r.chemin, r]))
  const lignes = courant.data?.map(l => {
    const valeur = l.chemin.split('.').reduce<unknown>((obj, cle) => obj && typeof obj === 'object'
      ? (obj as Record<string, unknown>)[cle] : undefined, surcharges)
    return valeur === undefined ? l : { ...l, valeur }
  }).filter(l => (l.chemin + l.description).toLowerCase().includes(search.toLowerCase()) && (!comparer || JSON.stringify(l.valeur) !== JSON.stringify(valeurs.get(l.chemin)?.valeur)))
  const format = (l?: LigneParametre) => !l ? '—' : typeof l.valeur === 'object' ? JSON.stringify(l.valeur) : String(l.valeur)
  return <div className="page"><header><h1>{comparer ? 'Comparaison des scénarios' : 'Paramètres des scénarios'}</h1><p>{comparer ? 'Écarts entre les paramètres du scénario actif et ceux du scénario de comparaison.' : 'Inventaire des paramètres du scénario ' + lib(scenario) + '.'}</p></header>
    <p><a href={comparer ? '#scenarios' : '#comparaison'}>{comparer ? 'Modifier les paramètres' : 'Comparer les paramètres de deux scénarios'}</a></p>
    {children}
    <div className="filters">{comparer && <label>Comparer aux valeurs initiales de <select value={autre} onChange={e => setAutre(e.target.value)}>{scenarios.map(s => <option value={s} key={s}>{lib(s)}</option>)}</select></label>}
    <input aria-label="Rechercher un paramètre" placeholder="Rechercher un paramètre…" value={search} onChange={e => setSearch(e.target.value)} /></div>
    <Etat error={courant.error || base.error} loading={!courant.data || (comparer && !base.data)} />
    {courant.data && (!comparer || base.data) && <section className="panel"><div className="panel-head"><h2>{comparer ? 'Différences' : 'Inventaire'}</h2><span className="badge provisoire">{courant.data.filter(l => l.statut === 'provisoire').length} provisoires</span></div><div className="table-scroll"><table><thead><tr><th>Paramètre</th>{comparer && <th>{lib(autre)}</th>}<th>{lib(scenario)}</th><th>Unité</th><th>Statut</th></tr></thead><tbody>{lignes?.map(l => <tr key={l.chemin}><td><strong>{l.chemin}</strong><small>{l.description} · {l.source}</small></td>{comparer && <td>{format(valeurs.get(l.chemin))}</td>}<td>{format(l)}</td><td>{l.unite}</td><td><Badge value={l.statut}/></td></tr>)}</tbody></table></div>{!lignes?.length && <Etat empty={comparer ? 'Aucune différence pour cette sélection.' : 'Aucun paramètre correspondant.'}/>}</section>}
  </div>
}
export function Journal({ revision }: { revision: number }) {
  const { data, error } = useResource(String(revision), api.journal)
  return <div className="page"><header><h1>Journal des rejets techniques</h1><p>Les 100 derniers rejets enregistrés à la réception des signalements.</p></header><section className="panel"><Etat error={error} loading={!data} empty={data?.length === 0 ? 'Aucun rejet technique enregistré.' : undefined} />
    {!!data?.length && <div className="table-scroll"><table><thead><tr><th>Date</th><th>Source</th><th>Code</th><th>Motif</th></tr></thead><tbody>{data.map(r => <tr key={r.id}><td>{date(r.recu_le)}</td><td>{r.source || lib(r.canal)}</td><td>{lib(r.code)}</td><td>{r.message}</td></tr>)}</tbody></table></div>}
  </section></div>
}
