import { useState } from 'react'
import { apiSimulation, type Plan, type Simulation } from './api'
import { Courbe, type SerieCourbe } from './Courbe'
import { Badge, Icon, lib, nombre } from './ui'
import { EtudeIntervention } from './EtudeIntervention'

/** Slots catégoriels validés (bleu, orange) : simulation en cours, simulation épinglée. */
const COULEUR_COURANTE = '#2a78d6'
const COULEUR_EPINGLEE = '#eb6834'

const pct = (v: number) => `${nombre(Math.round(v * 1000) / 10)} %`
const entier = (v: number) => nombre(Math.round(v))
const decimal = (v: number) => nombre(Math.round(v * 10) / 10)

const COURBES: { cle: string; titre: string; sousTitre: string; format: (v: number) => string }[] = [
  { cle: 'depotoirs_actifs', titre: 'Dépotoirs sauvages actifs', sousTitre: 'nombre estimé', format: entier },
  { cle: 'stock_sauvage_m3', titre: 'Volume en dépôts sauvages', sousTitre: 'm³ accumulés', format: entier },
  { cle: 'collecte_t', titre: 'Déchets enlevés par les camions', sousTitre: 't / jour', format: decimal },
  { cle: 'couverture', titre: 'Part des déchets livrée aux points', sousTitre: '% de la production du jour', format: pct },
  { cle: 'taux_abonnement', titre: 'Taux d’abonnement à la pré-collecte', sousTitre: '% de la population', format: pct },
  { cle: 'points_satures', titre: 'Points de regroupement saturés', sousTitre: 'nombre (≥ 95 % de capacité)', format: entier },
]

const TUILES: { cle: string; titre: string; format: (v: number) => string; mieux: 'haut' | 'bas'; ecart: (a: number, b: number) => string }[] = [
  { cle: 'part_collectee', titre: 'Part des déchets collectée', format: pct, mieux: 'haut', ecart: (a, b) => `${a >= b ? '+' : ''}${decimal((a - b) * 100)} pts` },
  { cle: 'evolution_stock_sauvage', titre: 'Évolution des dépôts sauvages', format: v => `${v >= 0 ? '+' : ''}${pct(v)}`, mieux: 'bas', ecart: (a, b) => `${a >= b ? '+' : ''}${decimal((a - b) * 100)} pts` },
  { cle: 'depotoirs_actifs_final', titre: 'Dépotoirs actifs en fin de période', format: entier, mieux: 'bas', ecart: (a, b) => `${a >= b ? '+' : ''}${entier(a - b)}` },
  { cle: 'taux_abonnement_final', titre: 'Abonnement en fin de période', format: pct, mieux: 'haut', ecart: (a, b) => `${a >= b ? '+' : ''}${decimal((a - b) * 100)} pts` },
  { cle: 'tournees_non_assurees', titre: 'Tournées non assurées (pannes)', format: entier, mieux: 'bas', ecart: (a, b) => `${a >= b ? '+' : ''}${entier(a - b)}` },
  { cle: 'cout_par_tonne_fcfa', titre: 'Coût par tonne collectée', format: v => entier(v) + ' FCFA', mieux: 'bas', ecart: (a, b) => `${a >= b ? '+' : ''}${entier(a - b)} FCFA` },
]

interface Props {
  plan: Plan | null
  scenarios: string[]
  courante: Simulation | null
  epinglee: Simulation | null
  setCourante: (s: Simulation | null) => void
  setEpinglee: (s: Simulation | null) => void
}

const nomSimulation = (s: Simulation) => `Plan n°${s.plan_id} · paramètres « ${lib(s.scenario_parametres)} »`

export function SimulationPage({ plan, scenarios, courante, epinglee, setCourante, setEpinglee }: Props) {
  const [scenario, setScenario] = useState('')
  const [jours, setJours] = useState(90)
  const [enCours, setEnCours] = useState(false)
  const [erreur, setErreur] = useState('')
  const [tableaux, setTableaux] = useState(false)
  const [vue, setVue] = useState<'intervention' | 'series'>('intervention')

  async function lancer() {
    if (!plan) return
    setEnCours(true)
    setErreur('')
    try {
      setCourante(await apiSimulation.lancer({ plan_id: plan.id, scenario: scenario || plan.scenario, jours }))
    } catch (e) {
      setErreur(e instanceof Error ? e.message : String(e))
    } finally {
      setEnCours(false)
    }
  }

  const runs = [courante && { s: courante, couleur: COULEUR_COURANTE }, epinglee && { s: epinglee, couleur: COULEUR_EPINGLEE }]
    .filter(Boolean) as { s: Simulation; couleur: string }[]

  return <div className="page simulation">
    <header><h1>Simulation de la collecte</h1>
      <p>{plan ? `Plan n°${plan.id} · ${lib(plan.scenario)} · ${plan.indicateurs.points} points de regroupement` : 'Calculez un plan pour étudier les décisions de la mairie.'}</p></header>
    <nav className="simulation-tabs" aria-label="Vue de simulation">
      <button aria-pressed={vue === 'intervention'} onClick={() => setVue('intervention')}>Étude d’intervention</button>
      <button aria-pressed={vue === 'series'} onClick={() => setVue('series')}>Analyse multi-scénarios</button>
    </nav>
    {vue === 'intervention' ? plan ? <EtudeIntervention key={plan.id} plan={plan}/> :
      <a href="#carte">Ouvrir la carte pour calculer un plan</a> : <>

    <div className="filters">
      <span className="note">{plan ? <>Plan simulé : <b>n°{plan.id} · {lib(plan.scenario)}</b></> : 'Aucun plan calculé'}</span>
      <label>Paramètres <select value={scenario || plan?.scenario || ''} onChange={e => setScenario(e.target.value)}>
        {scenarios.map(s => <option key={s} value={s}>{lib(s)}</option>)}</select></label>
      <label>Horizon <select value={jours} onChange={e => setJours(Number(e.target.value))}>
        {[30, 90, 180].map(j => <option key={j} value={j}>{j} jours</option>)}</select></label>
      <button className="primary" disabled={!plan || enCours} onClick={() => void lancer()}>
        <Icon name="comparaison" />{enCours ? 'Simulation…' : 'Lancer la simulation'}</button>
      <button disabled={!courante} onClick={() => { setEpinglee(courante); setCourante(null) }}>Épingler pour comparer</button>
      {epinglee && <button onClick={() => setEpinglee(null)}>Retirer l’épinglée</button>}
      <label className="case"><input type="checkbox" checked={tableaux} onChange={e => setTableaux(e.target.checked)} />Tableaux</label>
    </div>
    {erreur && <p className="notice error" role="alert">Simulation impossible · {erreur}</p>}
    {!plan && <p className="notice">Calculez d’abord un plan depuis la carte opérationnelle.</p>}
    {plan && !runs.length && !enCours && <p className="notice">Lancez une simulation du plan n°{plan.id}. Astuce : épinglez-la, changez
      les paramètres (par exemple « Saison des pluies ») et relancez pour comparer le même plan dans deux situations.</p>}

    {runs.length > 0 && <>
      <section className="sim-tuiles">{TUILES.map(t => {
        const c = courante?.synthese[t.cle]
        const e = epinglee?.synthese[t.cle]
        const principal = c ?? e
        if (!principal) return null
        const delta = c && e ? c.moyenne - e.moyenne : null
        const meilleur = delta === null || delta === 0 ? null : (delta > 0) === (t.mieux === 'haut')
        return <article key={t.cle} className="panel">
          <h2>{t.titre}</h2>
          <b>{t.format(principal.moyenne)}</b>
          <small>P10–P90 : {t.format(principal.p10)} – {t.format(principal.p90)}</small>
          {delta !== null && e && c && <small className={'ecart ' + (meilleur === null ? '' : meilleur ? 'mieux' : 'moins-bien')}>
            {meilleur === null ? '=' : meilleur ? '▲ mieux' : '▼ moins bien'} · {t.ecart(c.moyenne, e.moyenne)} vs épinglée</small>}
        </article>
      })}</section>

      <section className="sim-legende panel padded">
        {runs.map(({ s, couleur }) => <div key={couleur}><i style={{ background: couleur }} />
          <span><b>{s === courante ? 'Simulation en cours' : 'Simulation épinglée'}</b> · {nomSimulation(s)} · {s.jours} jours ·
            {' '}{s.repetitions} tirages · {nombre(s.duree_s)} s</span></div>)}
        <Badge value="estimee" />
      </section>

      <section className="sim-grille">{COURBES.map(c => {
        const series: SerieCourbe[] = runs.filter(r => r.s.indicateurs[c.cle]).map(r => ({
          nom: r.s === courante ? 'En cours' : 'Épinglée', couleur: r.couleur, ...r.s.indicateurs[c.cle],
        }))
        return <div key={c.cle} className="panel padded"><Courbe titre={c.titre} sousTitre={c.sousTitre} series={series}
          format={c.format} tableau={tableaux} /></div>
      })}</section>

      <section className="panel padded"><h2>Hypothèses du modèle</h2>
        <ul className="hypotheses">{(courante ?? epinglee)?.hypotheses.map(h => <li key={h}>{h}</li>)}</ul></section>
    </>}
    </>}
  </div>
}
