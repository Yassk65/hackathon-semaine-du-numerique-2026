import { useEffect, useRef, useState } from 'react'
import { apiSimulation, type InterventionSimulation, type Plan, type Simulation } from './api'
import { Courbe } from './Courbe'
import { nombre } from './ui'

const initial: InterventionSimulation = { jour: 8, camions_location: 1, renfort_laabal: 0, subvention_fcfa: 0 }
const metriques = [
  ['stock_sauvage_m3', 'Volume des dépôts sauvages', 'm³'],
  ['collecte_t', 'Collecte quotidienne', 't/j'],
  ['tournees_non_assurees', 'Tournées non assurées', 'tournées/j'],
  ['cout_fcfa', 'Dépense quotidienne', 'FCFA/j'],
] as const

function Reglage({ label, min, max, step = 1, value, unit, change }: {
  label: string; min: number; max: number; step?: number; value: number; unit: string; change: (v: number) => void
}) {
  return <label className="reglage"><span>{label}<b>{nombre(value)} {unit}</b></span>
    <input type="range" min={min} max={max} step={step} value={value} onChange={e => change(Number(e.target.value))}/>
  </label>
}

interface Etude { base: Simulation; option: Simulation; action: InterventionSimulation }
const signe = (v: number) => (v > 0 ? '+' : '') + nombre(Math.round(v))

export function EtudeIntervention({plan}: {plan: Plan}) {
  const [jours, horizon] = useState(30)
  const [action, regler] = useState(initial)
  const [etude, resultat] = useState<Etude | null>(null)
  const [calcul, occuper] = useState(true)
  const [erreur, signaler] = useState('')
  const [essai, reessayer] = useState(0)
  const [indicateur, choisir] = useState(0)
  const references = useRef(new Map<number,Simulation>())
  const file = useRef<Promise<void>>(Promise.resolve())

  useEffect(() => {
    let actif = true
    occuper(true)
    signaler('')
    // Regrouper les mouvements du curseur. Un seul calcul par écran à la fois.
    const timer = window.setTimeout(() => {
      file.current = file.current.then(async () => {
        if (!actif) return
        try {
          let base = references.current.get(jours)
          if (!base) {
            base = await apiSimulation.lancer({plan_id:plan.id, jours})
            references.current.set(jours,base)
          }
          if (!actif) return
          const option = await apiSimulation.lancer({plan_id:plan.id, jours, intervention:action})
          if (!actif) return
          if (!option.intervention) throw new Error('L’API en service doit être redémarrée pour prendre en compte les interventions.')
          resultat({base,option,action})
        } catch (e) {
          if (actif) signaler(e instanceof Error ? e.message : String(e))
        } finally {
          if (actif) occuper(false)
        }
      })
    },400)
    return () => { actif = false; window.clearTimeout(timer) }
  },[plan.id,jours,action,essai])

  const [cle,titre,unite] = metriques[indicateur]
  const delta = (k:string) => etude!.option.synthese[k].moyenne-etude!.base.synthese[k].moyenne
  const zones = Object.entries(etude?.option.stock_final_par_zone_m3 ?? {}).sort((a,b) => b[1].moyenne-a[1].moyenne)
  return <div className="etude">
    <aside className="panel reglages"><h2>Décision à tester</h2>
      <label>Durée de l’étude <select value={jours} onChange={e => { const n=Number(e.target.value); horizon(n); regler({...action,jour:Math.min(n,action.jour)}) }}>
        {[30,60,90].map(n => <option key={n} value={n}>{n} jours</option>)}</select></label>
      <Reglage label="Jour de début" unit="" min={1} max={jours} value={action.jour} change={jour => regler({...action,jour})}/>
      <Reglage label="Camions loués" unit="" min={0} max={10} value={action.camions_location} change={camions_location => regler({...action,camions_location})}/>
      <Reglage label="Brigade affectée aux points saturés" unit="%" min={0} max={100} step={5} value={Math.round(100*action.renfort_laabal)} change={v => regler({...action,renfort_laabal:v/100})}/>
      <Reglage label="Aide mensuelle par ménage abonné" unit="FCFA" min={0} max={2000} step={100} value={action.subvention_fcfa} change={subvention_fcfa => regler({...action,subvention_fcfa})}/>
      <button onClick={() => regler({...action,camions_location:0,renfort_laabal:0,subvention_fcfa:0})}>Retirer les mesures</button>
      <small role="status">{calcul ? 'Recalcul des trajectoires…' : erreur ? 'Calcul interrompu' : 'Comparaison à jour'}</small>
    </aside>
    <div className="impact">
      {erreur && <div role="alert" className="notice error">{erreur} <button onClick={() => reessayer(n=>n+1)}>Réessayer</button></div>}
      {!etude && !erreur && <section className="panel padded"><h2>Calcul du plan témoin et de l’intervention</h2><progress aria-label="Simulation en cours"/></section>}
      {etude && <><section className="impact-bilan"><h2>Effet estimé sur {etude.option.jours} jours</h2>
        <p>À partir de J{etude.action.jour} · {etude.action.camions_location} camion(s) loué(s) · {nombre(etude.action.renfort_laabal*100)} % de la brigade en renfort · {nombre(etude.action.subvention_fcfa)} FCFA d’aide</p>
        {(calcul || erreur) && <small>Dernière comparaison calculée</small>}
        <div className="impact-chiffres">{[
          ['Collecte cumulée','dechets_collectes_t','t'],['Stock sauvage final','stock_sauvage_final_m3','m³'],['Dépense cumulée','cout_total_fcfa','FCFA']
        ].map(([label,k,u])=><div key={k}><span>{label}</span><strong>{signe(delta(k))} <small>{u}</small></strong><small>Écart au plan témoin</small></div>)}</div>
        <p className="budget-etude">Dépense moyenne simulée : <b>{nombre(Math.round(etude.option.synthese.cout_total_fcfa.moyenne))} FCFA</b>
          {' '}pour une enveloppe indicative de {nombre(Math.round(plan.indicateurs.budget_mensuel_fcfa*etude.option.jours/30))} FCFA sur la période.</p>
      </section>
      <section className="panel padded"><select aria-label="Indicateur de trajectoire" value={indicateur} onChange={e=>choisir(Number(e.target.value))}>
        {metriques.map((m,i)=><option key={m[0]} value={i}>{m[1]}</option>)}</select>
        <Courbe titre={titre} sousTitre={unite+' · moyenne et intervalle P10–P90'} intervention={etude.action.jour}
          format={v=>nombre(Math.round(v))} series={[
            {nom:'Plan témoin',couleur:'#687787',...etude.base.indicateurs[cle]},
            {nom:'Avec intervention',couleur:'#087a52',...etude.option.indicateurs[cle]}
          ]}/><small>{etude.option.repetitions} tirages par trajectoire · mêmes graines · paramètres du plan n°{plan.id}</small>
      </section>
      {!!zones.length && <section className="panel"><div className="panel-head"><h2>Dépôts restant à traiter à J{etude.option.jours}</h2></div>
        <div className="table-scroll"><table><thead><tr><th>Zone du plan</th><th>Témoin</th><th>Avec intervention</th><th>Écart</th></tr></thead>
        <tbody>{zones.map(([zone,v])=>{const temoin=etude.base.stock_final_par_zone_m3?.[zone]?.moyenne ?? 0
          return <tr key={zone}><td>{zone}</td><td>{nombre(temoin)} m³</td><td>{nombre(v.moyenne)} m³</td><td>{signe(v.moyenne-temoin)} m³</td></tr>
        })}</tbody></table></div></section>}
      </>}
    </div>
  </div>
}
