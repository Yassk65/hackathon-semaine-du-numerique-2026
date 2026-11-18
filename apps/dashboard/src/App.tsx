import { useCallback, useEffect, useState } from 'react'
import { api, apiEvenements, apiPlan, type Plan, type Simulation } from './api'
import { AUCUN_EVENEMENT, type Evenements, surcharges } from './evenements'
import { EditeurScenario } from './EditeurScenario'
import { SimulationPage } from './SimulationPage'
import { CarteOperationnelle } from './CarteOperationnelle'
import { FileLaabal } from './FileLaabal'
import { Journal, Parametres } from './Parametres'
import { Rapports } from './Rapports'
import { Etat, Icon, lib, useResource } from './ui'
import './App.css'

const navigation = [
  ['carte','carte','Carte'], ['file-laabal','file','File Laabal'], ['scenarios','scenarios','Scénarios'],
  ['comparaison','comparaison','Comparaison'], ['simulation','simulation','Simulation'], ['plan-arrondissement','rapports','Plan d’arrondissement'], ['journal','journal','Journal'],
] as const
function pageActive() {
  return navigation.find(([id]) => id === window.location.hash.slice(1))?.[0] ?? 'carte'
}

export default function App() {
  const [page, setPage] = useState(pageActive)
  const [scenario, choisir] = useState('reference')
  const [revision, setRevision] = useState(0)
  const [modifications, setModifications] = useState<Record<string, Evenements>>(() => {
    try { return JSON.parse(sessionStorage.getItem('ouaga.scenarios.v1') ?? '{}') ?? {} }
    catch { return {} }
  })
  useEffect(() => {
    try { sessionStorage.setItem('ouaga.scenarios.v1', JSON.stringify(modifications)) }
    catch { /* Les réglages restent disponibles en mémoire si le stockage est plein. */ }
  }, [modifications])
  const evts = modifications[scenario] ?? AUCUN_EVENEMENT
  function setEvts(action: React.SetStateAction<Evenements>) {
    setModifications(tous => ({ ...tous, [scenario]: typeof action === 'function'
      ? action(tous[scenario] ?? AUCUN_EVENEMENT) : action }))
  }
  const base = useResource(scenario + revision, useCallback(() => apiEvenements.parametres(scenario), [scenario]))
  const [plan, setPlan] = useState<Plan | null>(null)
  const [simCourante, setSimCourante] = useState<Simulation | null>(null)
  const [simEpinglee, setSimEpinglee] = useState<Simulation | null>(null)
  useEffect(() => { apiPlan.dernier().then(setPlan).catch(() => setPlan(null)) }, [])
  const recharger = () => setRevision(n => n + 1)
  useEffect(() => {
    const lire = () => setPage(pageActive())
    window.addEventListener('hashchange', lire)
    return () => window.removeEventListener('hashchange', lire)
  }, [])
  useEffect(() => {
    const tester = () => setRevision(n => n+1)
    window.addEventListener('online', tester)
    return () => window.removeEventListener('online', tester)
  }, [])
  const key = String(revision)
  const sante = useResource(key, api.sante)
  const scenarios = useResource(key, api.scenarios)
  const zones = useResource(key, api.arrondissements)
  const sig = useResource(key, api.signalements)
  const attente = sig.data?.features.filter(f => f.properties.statut === 'a_verifier').length
  const erreur = sig.error || zones.error || scenarios.error || sante.error
  return <div className="app"><header className="topbar">
    <div className="brand"><span className="brand-icon" aria-hidden="true">♻</span><strong>Assainissement de Ouaga</strong><span className="commune">Commune de Ouagadougou</span></div>
    <div className="top-actions"><select aria-label="Scénario actif" value={scenario} disabled={!scenarios.data?.length} onChange={e => choisir(e.target.value)}>{(scenarios.data ?? [scenario]).map(s => <option key={s} value={s}>Scénario · {lib(s)}</option>)}</select>
    <span className="api-status" role="status"><i className={sante.data?.ok ? 'online' : sante.error ? 'offline' : ''}/>{sante.data?.ok ? 'API connectée' : sante.error ? 'API injoignable' : 'Connexion…'}</span></div></header>
    <aside className="rail"><nav aria-label="Navigation principale">{navigation.map(([id,icon,label]) => <a key={id} href={'#'+id} aria-current={id === page ? 'page' : undefined}><Icon name={icon}/><span>{label}</span>{id === 'file-laabal' && attente !== undefined && <b className="count">{attente}</b>}</a>)}</nav>
      <footer>Source cartographique<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap (ODbL)</a></footer></aside>
    <main>{erreur && <div className="banner" role="alert"><span>Données indisponibles · {erreur}</span><button onClick={recharger}>Réessayer</button></div>}
      {base.error && <div className="banner" role="alert">{base.error}<button onClick={recharger}>Réessayer</button></div>}
      {page === 'carte' && <CarteOperationnelle key={scenario} base={base.data ?? null} evts={evts} setEvts={setEvts} zones={zones.data} signalements={sig.data} scenarios={scenarios.data ?? []} scenario={scenario} choisir={choisir} recharger={recharger} plan={plan} surNouveauPlan={setPlan}/>}
      {page === 'file-laabal' && <FileLaabal signalements={sig.data} revision={revision} recharger={recharger}/>}
      {(page === 'scenarios' || page === 'comparaison') && <Parametres surcharges={surcharges(evts,base.data ?? null)} scenario={scenario} scenarios={scenarios.data ?? []} comparer={page === 'comparaison'} revision={revision}>
        {page === 'scenarios' && base.data && <EditeurScenario key={scenario} scenario={scenario} base={base.data} evts={evts} changer={setEvts} plan={plan} appliquer={p => { setPlan(p); setSimCourante(null) }}/>}
      </Parametres>}
      {page === 'plan-arrondissement' && (zones.data && sig.data ? <Rapports zones={zones.data} signalements={sig.data} scenario={scenario} plan={plan}/> : <Etat loading={!erreur} error={zones.error || sig.error}/>)}
      {page === 'journal' && <Journal revision={revision}/>}
      {page === 'simulation' && <SimulationPage plan={plan} scenarios={scenarios.data ?? []} courante={simCourante}
        epinglee={simEpinglee} setCourante={setSimCourante} setEpinglee={setSimEpinglee}/>}
    </main>
  </div>
}
