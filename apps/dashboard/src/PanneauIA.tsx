import { reserveA, usePeut } from './session'
import { useEffect, useState } from 'react'
import { apiIA, type Arbitrage, type Compromis, type Diagnostic, type Plan } from './api'
import { Icon, lib, nombre } from './ui'

interface Props {
  plan: Plan | null
  surNouveauPlan: (plan: Plan) => void
}

const SERIE = '#2a78d6' // slot catégoriel 1
const ICONE: Record<string, string> = { critique: '!', serieux: '!', attention: 'i', info: 'i' }
const millions = (fcfa: number) => nombre(Math.round(fcfa / 1e5) / 10) + ' M'

function decrire(c: Compromis) {
  const l = c.leviers
  return [l.camions_location ? `${l.camions_location} camion(s) loué(s)` : '',
    l.renfort_laabal ? `Laabal ${Math.round(l.renfort_laabal * 100)} % sur points saturés` : '',
    l.subvention_fcfa ? `subvention ${l.subvention_fcfa} FCFA/mois` : ''].filter(Boolean).join(' · ') || 'aucun levier'
}

/** Nuage du front de Pareto : coût mensuel (X) × risque sanitaire en indice 100 = sans levier (Y). */
function Pareto({ a }: { a: Arbitrage }) {
  const [survol, setSurvol] = useState<number | null>(null)
  const W = 320, H = 190, G = 40, D = 10, HT = 10, B = 28
  const pts = [...a.front.map(c => ({ c, x: c.cout_mensuel_fcfa, y: (100 * c.risque) / Math.max(a.sans_levier.risque, 1) }))]
  const base = { x: a.sans_levier.cout_mensuel_fcfa, y: 100 }
  const xs = [...pts.map(p => p.x), base.x], ys = [...pts.map(p => p.y), base.y]
  const x0 = Math.min(...xs) * 0.95, x1 = Math.max(...xs) * 1.05
  const y0 = Math.floor(Math.min(...ys) - 1), y1 = Math.ceil(Math.max(...ys) + 1)
  const px = (v: number) => G + ((v - x0) / Math.max(x1 - x0, 1)) * (W - G - D)
  const py = (v: number) => HT + (1 - (v - y0) / Math.max(y1 - y0, 1e-9)) * (H - HT - B)
  const reco = a.recommande
  const s = survol === null ? null : pts[survol]
  return <figure className="pareto">
    <figcaption><strong>Compromis possibles</strong><small>chaque point = une combinaison de leviers non dominée</small></figcaption>
    <div className="pareto-legende"><span><i className="rond" />Compromis</span><span><i className="anneau" />Recommandé</span>
      <span><i className="vide" />Sans levier</span></div>
    <div className="courbe-zone">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Front de Pareto : ${pts.length} compromis, coût en abscisse, risque en ordonnée`}>
        {[y0, (y0 + y1) / 2, y1].map(t => <g key={t}><line x1={G} x2={W - D} y1={py(t)} y2={py(t)} stroke="#e5e7eb" />
          <text x={G - 5} y={py(t) + 3} textAnchor="end" className="courbe-axe">{Math.round(t)}</text></g>)}
        {[x0, (x0 + x1) / 2, x1].map(t => <text key={t} x={px(t)} y={H - 10} textAnchor="middle" className="courbe-axe">{millions(t)}</text>)}
        <text x={G} y={H - 1} className="courbe-axe">coût mensuel (FCFA)</text>
        <circle cx={px(base.x)} cy={py(base.y)} r="5" fill="#fff" stroke="#6b7280" strokeWidth="2" />
        {pts.map((p, i) => <circle key={i} cx={px(p.x)} cy={py(p.y)} r={survol === i ? 6 : 4.5} fill={SERIE} stroke="#fff"
          strokeWidth="2" opacity={p.c.dans_budget ? 1 : 0.35} tabIndex={0}
          onPointerEnter={() => setSurvol(i)} onPointerLeave={() => setSurvol(null)} onFocus={() => setSurvol(i)} onBlur={() => setSurvol(null)} />)}
        {reco && <circle cx={px(reco.cout_mensuel_fcfa)} cy={py((100 * reco.risque) / Math.max(a.sans_levier.risque, 1))} r="9"
          fill="none" stroke="#111827" strokeWidth="2" pointerEvents="none" />}
      </svg>
      {s && <div className="courbe-infobulle" style={{ left: `${(px(s.x) / W) * 100}%` }} data-cote={px(s.x) / W > 0.55 ? 'gauche' : 'droite'}>
        <span className="courbe-jour">{decrire(s.c)}</span>
        <span className="courbe-ligne"><i style={{ background: SERIE }} /><b>{nombre(s.c.collecte_t_j)} t/j</b>
          <small>risque {Math.round(s.y)} (100 = sans levier) · {millions(s.c.cout_mensuel_fcfa)} FCFA/mois</small></span>
      </div>}
    </div>
    <small className="note">Risque : volume des dépôts sauvages pondéré par les écoles, marchés et centres de santé de chaque zone.</small>
  </figure>
}

export function PanneauIA({ plan, surNouveauPlan }: Props) {
  const [diag, setDiag] = useState<Diagnostic | null>(null)
  const [arb, setArb] = useState<Arbitrage | null>(null)
  const [etat, setEtat] = useState<'' | 'diagnostic' | 'arbitrage' | 'application'>('')
  const [erreur, setErreur] = useState('')
  const peutPlanifier = usePeut('planifier')

  useEffect(() => {
    setArb(null)
    setDiag(null)
    if (!plan) return
    let actif = true
    setEtat('diagnostic')
    apiIA.diagnostic(plan.id).then(d => { if (actif) setDiag(d) })
      .catch(e => { if (actif) setErreur(String(e)) })
      .finally(() => { if (actif) setEtat('') })
    return () => { actif = false }
  }, [plan])

  async function arbitrer() {
    if (!plan) return
    setEtat('arbitrage'); setErreur('')
    try { setArb(await apiIA.arbitrage(plan.id)) } catch (e) { setErreur(String(e)) } finally { setEtat('') }
  }
  async function appliquer() {
    if (!plan || !arb?.surcharges_plan) return
    setEtat('application'); setErreur('')
    try { surNouveauPlan(await apiIA.appliquer(plan.scenario, arb.surcharges_plan)) } catch (e) { setErreur(String(e)) } finally { setEtat('') }
  }

  if (!plan) return null
  return <section className="plan-panel ia-panel">
    <div className="between"><h2>Diagnostic de crise</h2><span className="badge estimee">IA · estimé</span></div>
    {etat === 'diagnostic' && <p className="note">Analyse du plan n°{plan.id}…</p>}
    {diag && <>
      <ul className="controles">{diag.constats.map(c => <li key={c.code} className={'gravite-' + c.gravite}>
        <span aria-hidden="true">{ICONE[c.gravite]}</span><div><strong>{c.titre} <em>· {lib(c.gravite)}</em></strong>
          <small>{c.message}</small></div></li>)}</ul>
      {!diag.constats.length && <p className="note">Aucune tension majeure détectée dans ce plan.</p>}
      <p className="note">Analyse déterministe : chaque chiffre est recalculé à partir du plan et des paramètres, sans modèle de langage.</p>
    </>}

    <button className="wide" disabled={etat !== ''} onClick={() => void arbitrer()}>
      <Icon name="simulation" />{etat === 'arbitrage' ? 'Recherche des compromis… (≈ 3 s)' : 'Chercher des compromis (NSGA-II)'}</button>
    {arb && <>
      <Pareto a={arb} />
      <p className="notice">{arb.explication}</p>
      {arb.recommande && <button className="primary wide" disabled={etat !== '' || !peutPlanifier} title={peutPlanifier ? undefined : reserveA('planifier')} onClick={() => void appliquer()}>
        <Icon name="scenarios" />{etat === 'application' ? 'Recalcul du plan avec le compromis…' : 'Appliquer le compromis (recalcule le plan)'}</button>}
      <details><summary>Tableau des {arb.front.length} compromis</summary>
        <div className="table-scroll"><table><thead><tr><th>Leviers</th><th>Collecte</th><th>Risque</th><th>Coût/mois</th></tr></thead><tbody>
          <tr><td>Sans levier</td><td>{nombre(arb.sans_levier.collecte_t_j)} t/j</td><td>100</td><td>{millions(arb.sans_levier.cout_mensuel_fcfa)}</td></tr>
          {arb.front.map((c, i) => <tr key={i} className={c === arb.recommande ? 'selected' : ''}><td>{decrire(c)}</td>
            <td>{nombre(c.collecte_t_j)} t/j</td><td>{Math.round((100 * c.risque) / Math.max(arb.sans_levier.risque, 1))}</td>
            <td>{millions(c.cout_mensuel_fcfa)}{c.dans_budget ? '' : ' (hors budget)'}</td></tr>)}
        </tbody></table></div></details>
      <p className="note">{arb.methode} · {arb.evaluations} évaluations sur {arb.horizon_jours} jours · {nombre(arb.duree_s)} s.
        L’IA recommande, la décision reste à la mairie.</p>
    </>}
    {erreur && <p className="notice error" role="alert">{erreur}</p>}
  </section>
}
