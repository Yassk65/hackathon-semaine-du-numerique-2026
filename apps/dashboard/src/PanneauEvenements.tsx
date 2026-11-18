import { reserveA, usePeut } from './session'
import { useState } from 'react'
import { apiEvenements, type ComparaisonAlgorithme, type ParametresBase } from './api'
import { AUCUN_EVENEMENT, type Evenements, nombreEvenements, surcharges } from './evenements'
import { lib, nombre } from './ui'

export type ModeCarte = 'aucun' | 'route' | 'quartier' | 'point'

interface Props {
  base: ParametresBase | null
  evenements: Evenements
  changer: (e: Evenements) => void
  mode: ModeCarte
  choisirMode: (m: ModeCarte) => void
  message: string
  enAttente: boolean
  scenario: string
}

/** Saisie des événements du jury : pannes, saison, routes fermées, quartier dessiné, valeurs clés. */
export function PanneauEvenements({ base, evenements: e, changer, mode, choisirMode, message, enAttente, scenario }: Props) {
  const [nom, setNom] = useState('Nouveau quartier')
  const [population, setPopulation] = useState(15000)
  const [comparaison, setComparaison] = useState<{ enCours: boolean; lignes?: ComparaisonAlgorithme[]; erreur?: string } | null>(null)
  const peutPlanifier = usePeut('planifier')
  const n = nombreEvenements(e, base)
  if (!base) return <section className="plan-panel"><h2>Événements en direct</h2><p className="note">Chargement des paramètres…</p></section>

  const saison = e.saison ?? base.reseau.saison
  const fermer = e.fermerNonRevetu ?? base.reseau.fermer_non_revetu_pluies
  const algo = e.algorithme ?? base.optimisation?.algorithme ?? 'graphes'
  async function comparer() {
    setComparaison({ enCours: true })
    try {
      const r = await apiEvenements.comparerAlgorithmes(scenario, surcharges(e, base))
      setComparaison({ enCours: false, lignes: r.resultats })
    } catch (x) { setComparaison({ enCours: false, erreur: x instanceof Error ? x.message : String(x) }) }
  }
  const vitesse = e.vitessePluiesPct ?? Math.round((base.reseau.baisse_vitesse_pluies ?? 0) * 100)
  const penalite = e.penalitePluies ?? base.reseau.penalite_non_revetu_pluies ?? 3
  function terminerQuartier() {
    if (e.brouillon.length < 3 || population <= 0) return
    changer({ ...e, quartiers: [...e.quartiers, { nom: nom.trim() || 'Nouveau quartier', population, polygone: e.brouillon }], brouillon: [] })
    choisirMode('aucun')
    setNom('Nouveau quartier')
  }

  if (!peutPlanifier) return <section className="plan-panel evt-panel"><h2>Événements en direct</h2>
    <p className="note">{reserveA('planifier')}. Vous voyez le plan ; la saisie des événements est réservée.</p></section>
  return <section className="plan-panel evt-panel">
    <div className="between"><h2>Événements en direct</h2>
      {n > 0 && (enAttente ? <span className="badge provisoire">{n} en attente de recalcul</span>
        : <span className="badge confirme">{n} appliqué(s) au plan</span>)}</div>

    <div className="evt-bloc"><h3>Flotte</h3>
      {base.flotte.types.map(t => {
        const total = e.flotte?.[t.type] ?? t.nombre
        const v = Math.min(total, e.pannes[t.type] ?? t.en_panne)
        const fixer = (x: number) => changer({ ...e, pannes: { ...e.pannes, [t.type]: Math.max(0, Math.min(total, x)) } })
        const taille = (x: number) => changer({ ...e, flotte: { ...e.flotte, [t.type]: Math.max(0, Math.min(99, x)) } })
        return <div key={t.type}><div className="evt-ligne"><span>{lib(t.type)}</span>
          <span className="evt-compteur"><button aria-label={`Un ${lib(t.type)} de moins dans la flotte`} onClick={() => taille(total - 1)}>−</button>
            <b aria-live="polite">{total}</b><button aria-label={`Un ${lib(t.type)} de plus dans la flotte`} onClick={() => taille(total + 1)}>+</button>
            <small>en flotte</small></span></div>
          <div className="evt-ligne"><span /><span className="evt-compteur"><button aria-label={`Un ${lib(t.type)} de moins en panne`} onClick={() => fixer(v - 1)}>−</button>
            <b aria-live="polite">{v}</b><button aria-label={`Un ${lib(t.type)} de plus en panne`} onClick={() => fixer(v + 1)}>+</button>
            <small>en panne</small></span></div></div>
      })}
    </div>

    <div className="evt-bloc"><h3>Saison et réseau</h3>
      <div className="segmented" role="group" aria-label="Saison">
        {(['seche', 'pluies'] as const).map(s => <button key={s} aria-pressed={saison === s} className={saison === s ? 'active' : ''}
          onClick={() => changer({ ...e, saison: s })}>{s === 'seche' ? 'Saison sèche' : 'Saison des pluies'}</button>)}
      </div>
      {saison === 'pluies' && <>
        <label className="evt-champ">Baisse de vitesse sur toutes les voies : {vitesse} %
          <input type="range" min={0} max={60} step={5} value={vitesse}
            onChange={x => changer({ ...e, vitessePluiesPct: Number(x.target.value) })} /></label>
        <label className="evt-champ">Voies non revêtues : temps de parcours ×{String(penalite).replace('.', ',')}
          <input type="range" min={1} max={6} step={0.5} value={penalite} disabled={fermer}
            onChange={x => changer({ ...e, penalitePluies: Number(x.target.value) })} /></label>
      </>}
      <label className="evt-case"><input type="checkbox" checked={fermer} onChange={x => changer({ ...e, fermerNonRevetu: x.target.checked })} />
        En pluies, voies non revêtues impraticables (fermées)</label>
      <button className={mode === 'route' ? 'active wide' : 'wide'} aria-pressed={mode === 'route'}
        onClick={() => choisirMode(mode === 'route' ? 'aucun' : 'route')}>
        {mode === 'route' ? 'Cliquez sur une route à barrer… (terminer)' : 'Barrer une route sur la carte'}</button>
      {e.routes.map(r => <div className="evt-ligne" key={r.way_id}><span>Voie OSM {r.way_id} · {nombre(r.longueur_m)} m · {lib(r.classe ?? 'voie')}
        {r.revetu ? ' · revêtue' : ' · non revêtue'}</span>
        <button className="text-button" aria-label={`Rouvrir la voie ${r.way_id}`}
          onClick={() => changer({ ...e, routes: e.routes.filter(x => x.way_id !== r.way_id) })}>Rouvrir</button></div>)}
    </div>

    <div className="evt-bloc"><h3>Algorithme d'optimisation</h3>
      <div className="segmented" role="group" aria-label="Algorithme d'optimisation">
        {(['graphes', 'ortools'] as const).map(a => <button key={a} aria-pressed={algo === a} className={algo === a ? 'active' : ''}
          onClick={() => changer({ ...e, algorithme: a })}>{a === 'graphes' ? 'Théorie des graphes' : 'OR-Tools'}</button>)}
      </div>
      <p className="note">{algo === 'graphes'
        ? 'Dijkstra (distances réseau) · p-médiane de Teitz-Bart (points) · Clarke-Wright + 2-opt + Or-opt (tournées).'
        : 'Solveurs Google OR-Tools : CP-SAT (points) et Routing avec recherche locale guidée (tournées).'}</p>
      <button className="wide" disabled={!!comparaison && comparaison.enCours} onClick={() => void comparer()}>
        {comparaison?.enCours ? 'Comparaison en cours… (≈ 40 s)' : 'Comparer les deux algorithmes'}</button>
      {comparaison?.erreur && <p className="notice error">{comparaison.erreur}</p>}
      {comparaison?.lignes && <table className="table-algos"><thead><tr><th></th>
        {comparaison.lignes.map(l => <th key={l.algorithme}>{l.algorithme === 'graphes' ? 'Graphes' : 'OR-Tools'}</th>)}</tr></thead><tbody>
        {([['Collecte (t/j)', (l: ComparaisonAlgorithme) => nombre(l.collecte_t_j)],
          ['Couverture', (l: ComparaisonAlgorithme) => nombre(Math.round(l.couverture_precollecte * 1000) / 10) + ' %'],
          ['Kilomètres / jour', (l: ComparaisonAlgorithme) => nombre(Math.round(l.km_j))],
          ['Coût / tonne (FCFA)', (l: ComparaisonAlgorithme) => l.cout_par_tonne_fcfa ? nombre(l.cout_par_tonne_fcfa) : '—'],
          ['Camions utilisés', (l: ComparaisonAlgorithme) => String(l.camions_utilises_max)],
          ['Besoins non servis', (l: ComparaisonAlgorithme) => String(l.non_servis)],
          ['Contrôles verts', (l: ComparaisonAlgorithme) => `${l.controles_ok}/${l.controles}`],
          ['Temps de calcul', (l: ComparaisonAlgorithme) => nombre(l.duree_s) + ' s']] as const).map(([titre, f]) =>
          <tr key={titre}><td>{titre}</td>{comparaison.lignes!.map(l => <td key={l.algorithme}>{f(l)}</td>)}</tr>)}
      </tbody></table>}
    </div>

    <div className="evt-bloc"><h3>Points de regroupement</h3>
      <button className={mode === 'point' ? 'active wide' : 'wide'} aria-pressed={mode === 'point'}
        onClick={() => choisirMode(mode === 'point' ? 'aucun' : 'point')}>
        {mode === 'point' ? 'Cliquez sur la carte pour placer un point… (terminer)' : 'Ajouter un point sur la carte'}</button>
      <p className="note">Un point ajouté est toujours ouvert : l'algorithme réaffecte la demande et les tournées autour de lui.</p>
      {(e.points ?? []).map(p => <div className="evt-ligne" key={p.nom}><span>{p.nom} · {p.lat.toFixed(4)}, {p.lon.toFixed(4)}</span>
        <button className="text-button" onClick={() => changer({ ...e, points: (e.points ?? []).filter(x => x.nom !== p.nom) })}>Retirer</button></div>)}
    </div>

    <div className="evt-bloc"><h3>Nouveau quartier</h3>
      {mode !== 'quartier' && <button className="wide" onClick={() => { changer({ ...e, brouillon: [] }); choisirMode('quartier') }}>
        Dessiner un quartier sur la carte</button>}
      {mode === 'quartier' && <>
        <p className="note">Cliquez les sommets du quartier sur la carte ({e.brouillon.length} placé(s), 3 minimum).</p>
        <label className="evt-champ">Nom<input value={nom} maxLength={60} onChange={x => setNom(x.target.value)} /></label>
        <label className="evt-champ">Population<input type="number" min={1} step={1000} value={population}
          onChange={x => setPopulation(Number(x.target.value))} /></label>
        <div className="actions"><button className="primary" disabled={e.brouillon.length < 3 || population <= 0} onClick={terminerQuartier}>Ajouter le quartier</button>
          <button onClick={() => changer({ ...e, brouillon: e.brouillon.slice(0, -1) })} disabled={!e.brouillon.length}>Annuler le dernier sommet</button>
          <button onClick={() => { changer({ ...e, brouillon: [] }); choisirMode('aucun') }}>Abandonner</button></div>
      </>}
      {e.quartiers.map((q, i) => <div className="evt-ligne" key={i}><span>{q.nom} · {nombre(q.population)} hab.</span>
        <button className="text-button" onClick={() => changer({ ...e, quartiers: e.quartiers.filter((_, k) => k !== i) })}>Retirer</button></div>)}
    </div>

    <details className="evt-bloc"><summary>Population, abonnements, budget, points, fréquence</summary>
      <label className="evt-champ">Population totale (habitants)<input type="number" min={1000} step={50000} placeholder={nombre(base.population.total)}
        value={e.population ?? ''} onChange={x => changer({ ...e, population: x.target.value ? Number(x.target.value) : undefined })} /></label>
      <label className="evt-champ">Taux d'abonnement (%)<input type="number" min={0} max={100} step={5} placeholder={String(Math.round(base.abonnement.taux_initial * 100))}
        value={e.abonnementPct ?? ''} onChange={x => changer({ ...e, abonnementPct: x.target.value ? Number(x.target.value) : undefined })} /></label>
      <label className="evt-champ">Budget mensuel (M FCFA)<input type="number" min={1} placeholder={nombre(base.budget.mensuel_fcfa / 1e6)}
        value={e.budgetMfcfa ?? ''} onChange={x => changer({ ...e, budgetMfcfa: x.target.value ? Number(x.target.value) : null })} /></label>
      <label className="evt-champ">Points de regroupement max<input type="number" min={1} placeholder={String(base.points_regroupement.nb_max)}
        value={e.nbMax ?? ''} onChange={x => changer({ ...e, nbMax: x.target.value ? Number(x.target.value) : null })} /></label>
      <label className="evt-champ">Vidage des points (jours)<input type="number" min={1} max={7} placeholder={String(base.frequences.vidage_points_jours)}
        value={e.vidageJours ?? ''} onChange={x => changer({ ...e, vidageJours: x.target.value ? Number(x.target.value) : null })} /></label>
    </details>

    {message && <p className="notice" role="status">{message}</p>}
    {n > 0 && <button className="text-button" onClick={() => { changer(AUCUN_EVENEMENT); choisirMode('aucun') }}>Effacer tous les événements</button>}
  </section>
}
