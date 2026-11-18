import { useState } from 'react'
import type { ParametresBase } from './api'
import { AUCUN_EVENEMENT, type Evenements, nombreEvenements } from './evenements'
import { lib, nombre } from './ui'

export type ModeCarte = 'aucun' | 'route' | 'quartier'

interface Props {
  base: ParametresBase | null
  evenements: Evenements
  changer: (e: Evenements) => void
  mode: ModeCarte
  choisirMode: (m: ModeCarte) => void
  message: string
  enAttente: boolean
}

/** Saisie des événements du jury : pannes, saison, routes fermées, quartier dessiné, valeurs clés. */
export function PanneauEvenements({ base, evenements: e, changer, mode, choisirMode, message, enAttente }: Props) {
  const [nom, setNom] = useState('Nouveau quartier')
  const [population, setPopulation] = useState(15000)
  const n = nombreEvenements(e, base)
  if (!base) return <section className="plan-panel"><h2>Événements en direct</h2><p className="note">Chargement des paramètres…</p></section>

  const saison = e.saison ?? base.reseau.saison
  const fermer = e.fermerNonRevetu ?? base.reseau.fermer_non_revetu_pluies
  function terminerQuartier() {
    if (e.brouillon.length < 3 || population <= 0) return
    changer({ ...e, quartiers: [...e.quartiers, { nom: nom.trim() || 'Nouveau quartier', population, polygone: e.brouillon }], brouillon: [] })
    choisirMode('aucun')
    setNom('Nouveau quartier')
  }

  return <section className="plan-panel evt-panel">
    <div className="between"><h2>Événements en direct</h2>
      {n > 0 && (enAttente ? <span className="badge provisoire">{n} en attente de recalcul</span>
        : <span className="badge confirme">{n} appliqué(s) au plan</span>)}</div>

    <div className="evt-bloc"><h3>Flotte</h3>
      {base.flotte.types.map(t => {
        const total = e.flotte?.[t.type] ?? t.nombre
        const v = Math.min(total, e.pannes[t.type] ?? t.en_panne)
        const fixer = (x: number) => changer({ ...e, pannes: { ...e.pannes, [t.type]: Math.max(0, Math.min(total, x)) } })
        return <div className="evt-ligne" key={t.type}><span>{lib(t.type)} <small>({total})</small></span>
          <span className="evt-compteur"><button aria-label={`Un ${lib(t.type)} de moins en panne`} onClick={() => fixer(v - 1)}>−</button>
            <b aria-live="polite">{v}</b><button aria-label={`Un ${lib(t.type)} de plus en panne`} onClick={() => fixer(v + 1)}>+</button>
            <small>en panne</small></span></div>
      })}
    </div>

    <div className="evt-bloc"><h3>Saison et réseau</h3>
      <div className="segmented" role="group" aria-label="Saison">
        {(['seche', 'pluies'] as const).map(s => <button key={s} aria-pressed={saison === s} className={saison === s ? 'active' : ''}
          onClick={() => changer({ ...e, saison: s })}>{s === 'seche' ? 'Saison sèche' : 'Saison des pluies'}</button>)}
      </div>
      <label className="evt-case"><input type="checkbox" checked={fermer} onChange={x => changer({ ...e, fermerNonRevetu: x.target.checked })} />
        En pluies, fermer toutes les voies non revêtues (sinon : pénalité ×3)</label>
      <button className={mode === 'route' ? 'active wide' : 'wide'} aria-pressed={mode === 'route'}
        onClick={() => choisirMode(mode === 'route' ? 'aucun' : 'route')}>
        {mode === 'route' ? 'Cliquez sur une route à fermer… (terminer)' : 'Fermer une route sur la carte'}</button>
      {e.routes.map(r => <div className="evt-ligne" key={r.way_id}><span>Voie OSM {r.way_id} · {nombre(r.longueur_m)} m · {lib(r.classe ?? 'voie')}
        {r.revetu ? ' · revêtue' : ' · non revêtue'}</span>
        <button className="text-button" aria-label={`Rouvrir la voie ${r.way_id}`}
          onClick={() => changer({ ...e, routes: e.routes.filter(x => x.way_id !== r.way_id) })}>Rouvrir</button></div>)}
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

    <details className="evt-bloc"><summary>Budget, nombre de points, fréquence de vidage</summary>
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
