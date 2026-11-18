import { reserveA, usePeut } from './session'
import { useState } from 'react'
import { apiEvenements, type ParametresBase, type Plan } from './api'
import { AUCUN_EVENEMENT, type Evenements, surcharges } from './evenements'
import { lib, nombre } from './ui'

interface Props {
  scenario: string
  base: ParametresBase
  evts: Evenements
  changer: (e: Evenements) => void
  plan: Plan | null
  appliquer: (p: Plan) => void
}

function Champ({ titre, valeur, initial, min, max, step = 1, modifier }: {
  titre: string; valeur?: number | null; initial: number; min: number; max?: number
  step?: number | 'any'; modifier: (v: number | undefined) => void
}) {
  return <label>{titre}<input type="number" min={min} max={max} step={step}
    placeholder={String(initial)} value={valeur ?? ''} onChange={e => modifier(
      Number.isFinite(e.target.valueAsNumber) ? e.target.valueAsNumber : undefined
    )}/><small>Valeur initiale · {nombre(initial)}</small></label>
}

export function EditeurScenario({ scenario, base, evts, changer, plan, appliquer }: Props) {
  const [occupe, setOccupe] = useState(false)
  const peutPlanifier = usePeut('planifier')
  const [erreur, setErreur] = useState('')
  const s = surcharges(evts, base)
  const actuel = plan?.scenario === scenario
  const synchronise = actuel && JSON.stringify(plan.surcharges ?? {}) === JSON.stringify(s)
  async function recalculer(e: React.FormEvent) {
    e.preventDefault()
    if (occupe) return
    setOccupe(true)
    setErreur('')
    try { appliquer(await apiEvenements.calculer(scenario, s)) }
    catch (err) { setErreur(err instanceof Error ? err.message : String(err)) }
    finally { setOccupe(false) }
  }
  return <form className="panel padded scenario-editor" onSubmit={recalculer}>
    <h2>Modifier le scénario {lib(scenario)}</h2>
    <p>Un champ vide reprend la valeur initiale. Recalculez le plan pour appliquer vos réglages.</p>
    <fieldset disabled={occupe}>
      <Champ titre="Population (habitants)" initial={base.population.total} valeur={evts.population} min={1}
        modifier={v => changer({ ...evts, population: v })}/>
      <Champ titre="Ménages abonnés (%)" initial={Number((base.abonnement.taux_initial * 100).toFixed(8))} valeur={evts.abonnementPct} min={0} max={100} step="any"
        modifier={v => changer({ ...evts, abonnementPct: v })}/>
      <Champ titre="Budget mensuel (millions de FCFA)" initial={base.budget.mensuel_fcfa/1e6} valeur={evts.budgetMfcfa} min={0} step="any"
        modifier={v => changer({ ...evts, budgetMfcfa: v ?? null })}/>
      <Champ titre="Intervalle de vidage (jours)" initial={base.frequences.vidage_points_jours} valeur={evts.vidageJours} min={0.001} step="any"
        modifier={v => changer({ ...evts, vidageJours: v ?? null })}/>
      {base.flotte.types.map(t => <Champ key={t.type} titre={'Nombre de camions · ' + lib(t.type)} initial={t.nombre}
        valeur={evts.flotte?.[t.type]} min={0} modifier={v => {
          const flotte = { ...evts.flotte }
          if (v === undefined) delete flotte[t.type]
          else flotte[t.type] = v
          changer({ ...evts, flotte })
        }}/>)}
    </fieldset>
    <div className="actions"><button className="primary" type="submit" disabled={occupe || !peutPlanifier} title={peutPlanifier ? undefined : reserveA('planifier')}>{occupe ? 'Calcul du plan en cours…' : 'Recalculer le plan'}</button>
      <button type="button" disabled={occupe || !Object.keys(s).length} onClick={() => changer(AUCUN_EVENEMENT)}>Rétablir le scénario initial</button></div>
    {erreur && <p role="alert" className="notice error">{erreur}</p>}
    {actuel && <div className="notice" role="status"><strong>Plan n°{plan.id} · {synchronise ? 'paramètres appliqués' : 'paramètres à recalculer'}</strong>
      <p>{nombre(plan.indicateurs.population)} habitants · {nombre(plan.indicateurs.camions_disponibles)} camions disponibles · {nombre(plan.indicateurs.collecte_t_j)} t/j collectées · {nombre(plan.indicateurs.budget_mensuel_fcfa)} FCFA/mois</p>
      <a href="#tournees">Voir les tournées sur la carte</a> · <a href="#simulation">Simuler ce plan</a></div>}
  </form>
}
