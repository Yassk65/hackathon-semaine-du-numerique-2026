import { useCallback, useEffect, useState } from 'react'
import { api, apiEvenements, apiPlan, type Plan, type Simulation } from './api'
import { AUCUN_EVENEMENT, type Evenements, surcharges } from './evenements'
import { EditeurScenario } from './EditeurScenario'
import { SimulationPage } from './SimulationPage'
import { CarteOperationnelle } from './CarteOperationnelle'
import { CarteSignalements } from './CarteSignalements'
import { FileLaabal } from './FileLaabal'
import { Journal, Parametres } from './Parametres'
import { Rapports } from './Rapports'
import { Comptes } from './Comptes'
import { ImportIntelligent } from './ImportIntelligent'
import { ScenarioDashboardPage } from './features/scenarios/ScenarioDashboardPage'
import { FlotteCouts } from './features/flotte/FlotteCouts'
import { LIBELLES_ROLES, seDeconnecter, usePeut, useSession } from './session'
import { Etat, Icon, lib, useResource } from './ui'
import './App.css'
import './Terrain.css'

const navigation = [
  ['carte','carte','Carte des dépôts','Terrain'], ['file-laabal','file','Vérifier les signalements','Terrain'],
  ['import-ia','upload','Import intelligent','Terrain'],
  ['tournees','camion','Tournées de collecte','Planification'], ['impact','scenarios','Tester une panne','Planification'],
  ['simulation','simulation','Simuler la collecte','Planification'], ['comparer-scenarios','comparaison','Comparer des scénarios','Planification'],
  ['flotte-couts','camion','Flotte et coûts','Planification'], ['scenarios','scenarios','Paramètres des scénarios','Planification'],
  ['plan-arrondissement','rapports','Plans par arrondissement','Suivi'], ['journal','journal','Journal des rejets','Suivi'],
] as const
function pageActive() {
  const id = window.location.hash.slice(1)
  if (id === 'comptes' || id === 'comparaison') return id
  if (id.startsWith('file-laabal/')) return 'file-laabal'
  return navigation.find(([n]) => n === id)?.[0] ?? 'carte'
}

export default function App() {
  const utilisateur = useSession()
  const admin = usePeut('administrer')
  const [page, setPage] = useState(pageActive)
  const [menuOuvert, ouvrirMenu] = useState(true)
  const [suiviOuvert, ouvrirSuivi] = useState(() => ['plan-arrondissement', 'journal', 'comptes'].includes(page))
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
  const [planCharge, setPlanCharge] = useState(false)
  const [simCourante, setSimCourante] = useState<Simulation | null>(null)
  const [simEpinglee, setSimEpinglee] = useState<Simulation | null>(null)
  useEffect(() => { let actif = true
    apiPlan.dernier().then(p => { if (actif) setPlan(p) }).catch(() => {})
      .finally(() => { if (actif) setPlanCharge(true) })
    return () => { actif = false }
  }, [])
  const recharger = () => setRevision(n => n + 1)
  useEffect(() => {
    const lire = () => {
      const destination = pageActive()
      setPage(destination)
      if (['plan-arrondissement', 'journal', 'comptes'].includes(destination)) ouvrirSuivi(true)
    }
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
  return <div className={menuOuvert ? 'app' : 'app menu-masque'}><header className="topbar">
    <div className="entete-marque"><button className="bouton-menu" type="button" aria-controls="navigation-municipale" aria-expanded={menuOuvert}
      aria-label={menuOuvert ? 'Masquer le menu' : 'Afficher le menu'} onClick={() => ouvrirMenu(v => !v)}>
      <span aria-hidden="true">☰</span> Menu</button>
    <a className="brand" href="#carte"><span className="brand-icon"><Icon name="carte" /></span><strong>Assainissement de Ouaga</strong><span className="commune">Commune de Ouagadougou</span></a></div>
    <div className="top-actions">{['tournees','impact','comparaison','scenarios','plan-arrondissement'].includes(page) && <select aria-label="Scénario actif" value={scenario} disabled={!scenarios.data?.length} onChange={e => choisir(e.target.value)}>{(scenarios.data ?? [scenario]).map(s => <option key={s} value={s}>Scénario · {lib(s)}</option>)}</select>}
    <span className="api-status" role="status"><i className={sante.data?.ok ? 'online' : sante.error ? 'offline' : ''}/>{sante.data?.ok ? 'API connectée' : sante.error ? 'API injoignable' : 'Connexion…'}</span>
    {utilisateur && <span className="utilisateur" title={utilisateur.identifiant}><b>{utilisateur.nom}</b><small>{LIBELLES_ROLES[utilisateur.role]}</small></span>}
    {utilisateur?.auth !== false && <button className="deconnexion" onClick={() => void seDeconnecter()}>Se déconnecter</button>}</div></header>
    <aside id="navigation-municipale" hidden={!menuOuvert} className="rail"><label className="mobile-rubrique">Rubrique<select aria-label="Changer de rubrique" value={page === 'comparaison' ? 'scenarios' : page} onChange={e => { window.location.hash = e.target.value }}>
      {['Terrain','Planification','Suivi'].map(g => <optgroup label={g} key={g}>{navigation.filter(n => n[3] === g).map(([id,,label]) => <option key={id} value={id}>{label}</option>)}
      {g === 'Suivi' && admin && <option value="comptes">Comptes utilisateurs</option>}</optgroup>)}</select></label><nav aria-label="Navigation principale">{['Terrain','Planification','Suivi'].map(g => <div className="nav-groupe" key={g}>{g === 'Suivi' ? <button className="suivi-ouvrir" aria-expanded={suiviOuvert} onClick={() => ouvrirSuivi(v => !v)}>Documents et suivi {(suiviOuvert) ? '▾' : '▸'}</button> : <h2>{g}</h2>}
      {(g !== 'Suivi' || suiviOuvert) && navigation.filter(n => n[3] === g).map(([id,icon,label]) => <a key={id} href={'#'+id} aria-current={id === page || (id === 'scenarios' && page === 'comparaison') ? 'page' : undefined}><Icon name={icon}/><span>{label}</span>{id === 'file-laabal' && attente !== undefined && <b className="count">{attente}</b>}</a>)}
      {admin && g === 'Suivi' && (suiviOuvert) && <a href="#comptes" aria-current={page === 'comptes' ? 'page' : undefined}><Icon name="comptes" />Comptes utilisateurs</a>}</div>)}</nav>
      <footer>Source cartographique<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap (ODbL)</a></footer></aside>
    <main>{erreur && <div className="banner" role="alert"><span>Données indisponibles · {erreur}</span><button onClick={recharger}>Réessayer</button></div>}
      {base.error && <div className="banner" role="alert">{base.error}<button onClick={recharger}>Réessayer</button></div>}
      {page === 'carte' && <CarteSignalements zones={zones.data} signalements={sig.data} plan={plan} />}
      {(page === 'tournees' || page === 'impact') && <CarteOperationnelle incident={page === 'impact'} base={planCharge ? base.data ?? null : null} evts={evts} setEvts={setEvts} zones={zones.data} signalements={sig.data} scenario={scenario} recharger={recharger} plan={plan} surNouveauPlan={setPlan}/>}
      {page === 'file-laabal' && <FileLaabal signalements={sig.data} revision={revision} recharger={recharger}/>}
      {(page === 'scenarios' || page === 'comparaison') && <Parametres surcharges={surcharges(evts,base.data ?? null)} scenario={scenario} scenarios={scenarios.data ?? []} comparer={page === 'comparaison'} revision={revision}>
        {page === 'scenarios' && base.data && <EditeurScenario key={scenario} scenario={scenario} base={base.data} evts={evts} changer={setEvts} plan={plan} appliquer={p => { setPlan(p); setSimCourante(null) }}/>}
      </Parametres>}
      {page === 'plan-arrondissement' && (zones.data && sig.data ? <Rapports zones={zones.data} signalements={sig.data} scenario={scenario} plan={plan}/> : <Etat loading={!erreur} error={zones.error || sig.error}/>)}
      {page === 'journal' && <Journal revision={revision}/>}
      {page === 'comparer-scenarios' && <ScenarioDashboardPage />}
      {page === 'flotte-couts' && <FlotteCouts />}
      {page === 'import-ia' && <ImportIntelligent recharger={recharger} />}
      {page === 'comptes' && (admin ? <Comptes /> : <p className="notice error">Page réservée à l’administration.</p>)}
      {page === 'simulation' && <SimulationPage plan={plan} scenarios={scenarios.data ?? []} courante={simCourante}
        epinglee={simEpinglee} setCourante={setSimCourante} setEpinglee={setSimEpinglee}/>}
    </main>
  </div>
}
