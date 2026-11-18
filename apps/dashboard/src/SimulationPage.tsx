import { useState } from 'react'
import { apiSimulation, type EvenementSimulation, type Plan, type Simulation } from './api'
import { Courbe, type SerieCourbe } from './Courbe'
import { Badge, Icon, lib, nombre } from './ui'
import { EtudeIntervention } from './EtudeIntervention'
import { EvenementsSimulation } from './EvenementsSimulation'

/** Slots catégoriels validés (bleu, orange) : simulation en cours, simulation épinglée. */
const COULEUR_COURANTE = '#2a78d6'
const COULEUR_EPINGLEE = '#eb6834'

const pct = (v: number) => `${nombre(Math.round(v * 1000) / 10)} %`
const entier = (v: number) => nombre(Math.round(v))
const decimal = (v: number) => nombre(Math.round(v * 10) / 10)
const fcfa = (v: number) => `${nombre(Math.round(v))} FCFA`
const millions = (v: number) => `${nombre(Math.round(v / 1e5) / 10)} M FCFA`
const enJours = (v: number) => `${decimal(v)} j`

const COURBES: { cle: string; titre: string; sousTitre: string; format: (v: number) => string }[] = [
  { cle: 'depotoirs_actifs', titre: 'Dépotoirs sauvages actifs', sousTitre: 'nombre estimé', format: entier },
  { cle: 'stock_sauvage_m3', titre: 'Volume en dépôts sauvages', sousTitre: 'm³ accumulés', format: entier },
  { cle: 'collecte_t', titre: 'Déchets enlevés par les camions', sousTitre: 't / jour', format: decimal },
  { cle: 'couverture', titre: 'Part des déchets livrée aux points', sousTitre: '% de la production du jour', format: pct },
  { cle: 'taux_abonnement', titre: 'Taux d’abonnement à la pré-collecte', sousTitre: '% de la population', format: pct },
  { cle: 'points_satures', titre: 'Points de regroupement saturés', sousTitre: 'nombre (≥ 95 % de capacité)', format: entier },
  { cle: 'depotoirs_a_verifier', titre: 'Signalements en attente de vérification', sousTitre: 'dépotoirs signalés, pas encore visités', format: entier },
  { cle: 'depotoirs_valides_en_attente', titre: 'Dépotoirs validés en attente d’enlèvement', sousTitre: 'nombre', format: entier },
  { cle: 'budget_consomme', titre: 'Budget consommé', sousTitre: 'dépenses cumulées / budget au prorata', format: pct },
  { cle: 'cout_fcfa', titre: 'Coût d’exploitation du jour', sousTitre: 'FCFA / jour', format: millions },
]

const TUILES: { cle: string; titre: string; format: (v: number) => string; mieux: 'haut' | 'bas'; ecart: (a: number, b: number) => string }[] = [
  { cle: 'part_collectee', titre: 'Part des déchets collectée', format: pct, mieux: 'haut', ecart: (a, b) => `${a >= b ? '+' : ''}${decimal((a - b) * 100)} pts` },
  { cle: 'evolution_stock_sauvage', titre: 'Évolution des dépôts sauvages', format: v => `${v >= 0 ? '+' : ''}${pct(v)}`, mieux: 'bas', ecart: (a, b) => `${a >= b ? '+' : ''}${decimal((a - b) * 100)} pts` },
  { cle: 'depotoirs_actifs_final', titre: 'Dépotoirs actifs en fin de période', format: entier, mieux: 'bas', ecart: (a, b) => `${a >= b ? '+' : ''}${entier(a - b)}` },
  { cle: 'taux_abonnement_final', titre: 'Abonnement en fin de période', format: pct, mieux: 'haut', ecart: (a, b) => `${a >= b ? '+' : ''}${decimal((a - b) * 100)} pts` },
  { cle: 'tournees_non_assurees', titre: 'Tournées non assurées (pannes)', format: entier, mieux: 'bas', ecart: (a, b) => `${a >= b ? '+' : ''}${entier(a - b)}` },
  { cle: 'cout_par_tonne_fcfa', titre: 'Coût par tonne collectée', format: v => entier(v) + ' FCFA', mieux: 'bas', ecart: (a, b) => `${a >= b ? '+' : ''}${entier(a - b)} FCFA` },
  // KPI de la spécification (§4.3)
  { cle: 'taux_resorption_nombre', titre: 'Dépotoirs validés résorbés', format: pct, mieux: 'haut', ecart: (a, b) => `${a >= b ? '+' : ''}${decimal((a - b) * 100)} pts` },
  { cle: 'taux_resorption_volume', titre: 'Volume validé évacué', format: pct, mieux: 'haut', ecart: (a, b) => `${a >= b ? '+' : ''}${decimal((a - b) * 100)} pts` },
  { cle: 'temps_moyen_intervention_j', titre: 'Délai validation → évacuation', format: enJours, mieux: 'bas', ecart: (a, b) => `${a >= b ? '+' : ''}${decimal(a - b)} j` },
  { cle: 'part_budget_consommee', titre: 'Budget de la période consommé', format: pct, mieux: 'bas', ecart: (a, b) => `${a >= b ? '+' : ''}${decimal((a - b) * 100)} pts` },
  { cle: 'ecart_budget_mensuel_fcfa', titre: 'Reliquat mensuel projeté', format: millions, mieux: 'haut', ecart: (a, b) => `${a >= b ? '+' : ''}${millions(a - b)}` },
  { cle: 'deplacements_evites', titre: 'Équipages évités (pièges, fausses alertes)', format: entier, mieux: 'haut', ecart: (a, b) => `${a >= b ? '+' : ''}${entier(a - b)}` },
]

const POSTES: Record<string, string> = {
  equipes: 'Équipes des camions', carburant: 'Carburant et entretien (km)', traitement: 'Traitement au site final',
  reparation: 'Réparations (pannes)', brigade: 'Brigade Laabal', location: 'Location de camions', subvention: 'Aide à l’abonnement',
}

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
  const [vue, setVue] = useState<'intervention' | 'series'>('series')
  const [evenements, setEvenements] = useState<EvenementSimulation[]>([])
  const [enExport, setEnExport] = useState(false)
  const [jourExport, setJourExport] = useState<number | null>(null)
  const dateExport = Math.min(jourExport ?? jours, jours)

  async function lancer() {
    if (!plan) return
    setEnCours(true)
    setErreur('')
    try {
      setCourante(await apiSimulation.lancer({ plan_id: plan.id, scenario: scenario || plan.scenario, jours, evenements }))
    } catch (e) {
      setErreur(e instanceof Error ? e.message : String(e))
    } finally {
      setEnCours(false)
    }
  }

  async function exporter() {
    if (!plan) return
    setEnExport(true)
    setErreur('')
    try {
      const blob = await apiSimulation.exporter({ plan_id: plan.id, scenario: scenario || plan.scenario, jours, jour: dateExport, evenements })
      const lien = document.createElement('a')
      lien.href = URL.createObjectURL(blob)
      lien.download = `simulation_plan${plan.id}_${scenario || plan.scenario}_jour${dateExport}.geojson`
      lien.click()
      URL.revokeObjectURL(lien.href)
    } catch (e) {
      setErreur(e instanceof Error ? e.message : String(e))
    } finally {
      setEnExport(false)
    }
  }

  const runs = [courante && { s: courante, couleur: COULEUR_COURANTE }, epinglee && { s: epinglee, couleur: COULEUR_EPINGLEE }]
    .filter(Boolean) as { s: Simulation; couleur: string }[]

  return <div className="page simulation">
    <header><h1>Simulation de la collecte</h1>
      <p>{plan ? `Plan n°${plan.id} · ${lib(plan.scenario)} · ${plan.indicateurs.points} points de regroupement` : 'Calculez un plan pour étudier les décisions de la mairie.'}</p></header>
    <nav className="simulation-tabs" aria-label="Vue de simulation">
      <button aria-pressed={vue === 'series'} onClick={() => setVue('series')}>Simulation multi-agents · événements et KPI</button>
      <button aria-pressed={vue === 'intervention'} onClick={() => setVue('intervention')}>Étude d’intervention</button>
    </nav>
    {vue === 'intervention' ? plan ? <EtudeIntervention key={plan.id} plan={plan}/> :
      <a href="#tournees">Ouvrir les tournées pour calculer un plan</a> : <>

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
      <label>Jour à exporter <select value={jourExport === null ? '' : dateExport} onChange={e => setJourExport(e.target.value ? Number(e.target.value) : null)}>
        <option value="">Fin de période</option>{Array.from({length:jours}, (_,i) => <option key={i} value={i+1}>Jour {i+1}</option>)}</select></label>
      <button disabled={!plan || enExport} onClick={() => void exporter()} title="État simulé au jour sélectionné · points, dépotoirs, tournées, secteurs, zones inondées">
        {enExport ? 'Export…' : 'Exporter en GeoJSON'}</button>
      <label className="case"><input type="checkbox" checked={tableaux} onChange={e => setTableaux(e.target.checked)} />Tableaux</label>
    </div>
    {plan && <EvenementsSimulation plan={plan} jours={jours} evenements={evenements} onChange={setEvenements} />}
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

      <section className="sim-bas">
        {courante?.couts_par_poste && <CoutsParPoste s={courante} />}
        {(courante ?? epinglee)?.journal && <Journal s={(courante ?? epinglee)!} />}
      </section>

      <section className="panel padded"><h2>Hypothèses du modèle</h2>
        <ul className="hypotheses">{(courante ?? epinglee)?.hypotheses.map(h => <li key={h}>{h}</li>)}</ul></section>
    </>}
    </>}
  </div>
}

/** Coûts cumulés par poste (simulation en cours) : barres horizontales, une seule couleur, valeurs en texte. */
function CoutsParPoste({ s }: { s: Simulation }) {
  const lignes = Object.entries(s.couts_par_poste ?? {}).filter(([, v]) => v.moyenne > 0).sort((a, b) => b[1].moyenne - a[1].moyenne)
  const max = Math.max(1, ...lignes.map(([, v]) => v.moyenne))
  const total = lignes.reduce((t, [, v]) => t + v.moyenne, 0)
  const budget = s.budget?.enveloppe_horizon_fcfa
  return <article className="panel padded">
    <h2>Coûts d’exploitation par poste</h2>
    <p className="note">Cumul sur {s.jours} jours : <b>{millions(total)}</b>{budget ? <> pour une enveloppe de {millions(budget)}
      {' '}({pct(total / budget)})</> : null}.</p>
    <ul className="barres">{lignes.map(([poste, v]) => <li key={poste} title={`P10–P90 : ${fcfa(v.p10)} – ${fcfa(v.p90)}`}>
      <span>{POSTES[poste] ?? lib(poste)}</span>
      <i style={{ width: `${(v.moyenne / max) * 100}%`, background: COULEUR_COURANTE }} />
      <b>{millions(v.moyenne)}</b></li>)}</ul>
  </article>
}

const TYPES_JOURNAL: Record<string, string> = {
  reoptimisation: 'Réoptimisation', pluies: 'Pluies', budget: 'Budget', point_ouvert: 'Nouveau point',
  intervention: 'Décision', signalements: 'Signalements',
}

/** Journal des événements et des réoptimisations (premier tirage). */
function Journal({ s }: { s: Simulation }) {
  const entrees = s.journal ?? []
  return <article className="panel padded">
    <h2>Journal de la simulation</h2>
    <p className="note">Premier tirage · {entrees.length} entrée(s) · lieux sensibles : {s.lieux_sensibles === 'OSM'
      ? 'écoles, marchés et centres de santé OpenStreetMap' : 'hypothèse'}</p>
    {entrees.length ? <ol className="journal-sim">{entrees.map((e, i) => <li key={i}>
      <b>J{e.jour}</b><span className="reason">{TYPES_JOURNAL[e.type] ?? lib(e.type)}</span><span>{e.message}</span></li>)}</ol>
      : <p className="note">Aucun événement notable.</p>}
  </article>
}
