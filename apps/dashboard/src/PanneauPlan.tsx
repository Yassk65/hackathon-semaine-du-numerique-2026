import { reserveA, usePeut } from './session'
import { useEffect, useMemo, useState } from 'react'
import type { CoutsPlan, Plan } from './api'
import type { CouchesPlan } from './Carte'
import { Badge, date, Icon, lib, nombre } from './ui'

interface Props {
  plan: Plan | null
  scenario: string
  recalculer: () => void
  enCours: boolean
  nbEvenements: number
  evenementsEnAttente: boolean
  jour: number
  choisirJour: (jour: number) => void
  couches: CouchesPlan
  changerCouches: (c: CouchesPlan) => void
}

const millions = (fcfa: number) => nombre(Math.round(fcfa / 1e5) / 10) + ' M FCFA'

/** Coût moyen d'une journée de tournées, explicable à la main à partir des tarifs. */
function DetailCouts({ c, km }: { c: CoutsPlan; km: number }) {
  return <details className="cout-detail" open>
    <summary className="between"><strong>Coût moyen d'une journée : {nombre(c.total_j_fcfa)} FCFA</strong></summary>
    <p className="note">{c.perimetre} · moyenne sur {c.jours_cycle} jour(s) du cycle de vidage · {c.camions_jour} camion-jour(s).</p>
    <ul>
      <li><span>Équipages et amortissement (1 fois par camion et par jour)</span><b>{nombre(c.equipages_j_fcfa)} FCFA</b></li>
      <li><span>Kilomètres ({nombre(Math.round(km))} km/jour × tarif du camion)</span><b>{nombre(c.kilometres_j_fcfa)} FCFA</b></li>
      <li className="total"><span>Total des tournées</span><b>{nombre(c.total_j_fcfa)} FCFA</b></li>
      <li><span>Par tonne collectée ({nombre(c.tonnes_j)} t/jour)</span>
        <b>{c.cout_par_tonne_fcfa != null ? nombre(c.cout_par_tonne_fcfa) + ' FCFA' : '—'}</b></li>
    </ul>
    {c.cout_par_tonne_motif && <small>{c.cout_par_tonne_motif}</small>}
    <table className="tarifs"><thead><tr><th>Camion</th><th>Équipage /jour</th><th>FCFA /km</th><th>Utilisé</th><th>Statut</th></tr></thead>
      <tbody>{c.tarifs.map(t => { const u = c.par_type.find(p => p.type === t.type)
        return <tr key={t.type}><td>{lib(t.type)}</td><td>{nombre(t.cout_jour_fcfa)}</td><td>{nombre(t.cout_km_fcfa)}</td>
          <td className="nowrap">{u ? `${nombre(u.camions_jour / c.jours_cycle)} cam./j · ${nombre(Math.round(u.km / c.jours_cycle))} km/j` : '—'}</td>
          <td><Badge value={t.statut} /></td></tr> })}</tbody></table>
    <small>Source des tarifs : {c.source_tarifs}. <a href="#flotte-couts">Modifier les tarifs (avec motif)</a></small>
    <ul className="hors-cout">
      <li><span>Investissement ponctuel : {c.investissement_points.points_a_installer} point(s) × {nombre(c.investissement_points.cout_unitaire_fcfa)} FCFA</span>
        <b>{nombre(c.investissement_points.total_fcfa)} FCFA</b></li>
      <li><span>{c.investissement_points.note}</span></li>
      <li><span>{c.simulateur}</span></li>
    </ul>
  </details>
}

export function PanneauPlan({ plan, scenario, recalculer, enCours, nbEvenements, evenementsEnAttente, jour, choisirJour,
  couches, changerCouches }: Props) {
  const peutPlanifier = usePeut('planifier')
  const [ecoule, setEcoule] = useState(0)

  useEffect(() => {
    if (!enCours) return
    const debut = Date.now()
    const t = window.setInterval(() => setEcoule(Math.floor((Date.now() - debut) / 1000)), 250)
    return () => window.clearInterval(t)
  }, [enCours])

  const raisons = useMemo(() => {
    const groupes = new Map<string, { n: number; volume: number; tonnes: number }>()
    for (const n of plan?.non_servis ?? []) {
      const g = groupes.get(n.raison) ?? { n: 0, volume: 0, tonnes: 0 }
      g.n += 1
      g.volume += n.volume_m3_j ?? 0
      g.tonnes += n.charge_non_collectee_t ?? 0
      groupes.set(n.raison, g)
    }
    return [...groupes].sort((a, b) => b[1].n - a[1].n)
  }, [plan])

  const i = plan?.indicateurs
  const perime = plan && plan.scenario !== scenario
  return <section className="plan-panel">
    <div className="between"><h2>Plan de collecte</h2>{plan && <span className="badge estimee">Estimé</span>}</div>
    <button className="primary wide" disabled={enCours || !peutPlanifier} title={peutPlanifier ? undefined : reserveA('planifier')} onClick={() => void recalculer()} aria-busy={enCours}>
      <Icon name="scenarios" />{enCours ? `Recalcul en cours… ${ecoule} s`
        : `Recalculer · ${lib(scenario)}${nbEvenements ? ` + ${nbEvenements} événement(s)` : ''}`}
    </button>
    {enCours && <progress max={30} value={Math.min(ecoule, 30)} aria-label="Avancement estimé du recalcul" />}
    {!plan && !enCours && <p className="note">Aucun plan calculé. Lancez un recalcul pour placer les points de regroupement et
      organiser les tournées.</p>}
    {plan && i && <>
      <p className="note">Plan n°{plan.id} · <b>{plan.nom}</b> · {date(plan.calcule_le)} · calculé en {nombre(plan.duree_s)} s</p>
      {evenementsEnAttente && !perime && <p className="notice error">Des événements saisis ne sont pas encore dans ce plan :
        recalculez pour les appliquer.</p>}
      {perime && <p className="notice error">Le plan affiché correspond au scénario « {lib(plan.scenario)} ». Recalculez
        pour appliquer « {lib(scenario)} ».</p>}

      <div className="plan-kpis">
        <div><b>{nombre(i.collecte_t_j)} t</b><span>collectées / jour</span></div>
        <div><b>{Math.round(i.couverture_precollecte * 100)} %</b><span>pré-collecte couverte</span></div>
        <div><b>{i.camions_utilises_max} / {i.camions_disponibles}</b><span>camions utilisés</span></div>
        <div><b>{i.points}</b><span>points de regroupement</span></div>
        <div><b>{nombre(Math.round(i.km_j))} km</b><span>parcourus / jour</span></div>
        <div className={i.cout_mensuel_fcfa > i.budget_mensuel_fcfa ? 'alerte' : ''}><b>{millions(i.cout_mensuel_fcfa)}</b>
          <span>/ mois · budget {millions(i.budget_mensuel_fcfa)}</span></div>
      </div>

      {plan.couts ? <DetailCouts c={plan.couts} km={i.km_j} /> : i.cout_fixe_j_fcfa !== undefined && <div className="cout-detail">
        <div className="between"><strong>Coût du jour : {nombre(i.cout_j_fcfa)} FCFA</strong>
          <a href="#flotte-couts">Modifier les coûts</a></div>
        <small>Recalculez le plan pour obtenir le détail des coûts.</small>
      </div>}

      {plan.difference && <p className="note">Par rapport au plan n°{plan.difference.plan_precedent} :
        <b> {plan.difference.conserves}</b> points conservés, <b>{plan.difference.ajoutes}</b> ajoutés,
        <b> {plan.difference.retires}</b> retirés.</p>}

      <div className="layer-list"><h2>Couches du plan</h2>
        <label><input type="checkbox" checked={couches.points} onChange={e => changerCouches({ ...couches, points: e.target.checked })} />Points de regroupement</label>
        <label><input type="checkbox" checked={couches.tournees} onChange={e => changerCouches({ ...couches, tournees: e.target.checked })} />Tournées des camions</label>
        <label><input type="checkbox" checked={couches.nonServis} onChange={e => changerCouches({ ...couches, nonServis: e.target.checked })} />Besoins non servis</label>
        {plan.jours.length > 1 && <div className="segmented" role="group" aria-label="Jour du cycle de vidage">
          {plan.jours.map(j => <button key={j.jour} aria-pressed={j.jour === jour} className={j.jour === jour ? 'active' : ''}
            onClick={() => choisirJour(j.jour)}>Jour {j.jour + 1} · {j.tournees.length} camions</button>)}
        </div>}
      </div>

      <div><h3>Contrôles de cohérence</h3>
        <ul className="controles">{plan.controles.map(c => <li key={c.nom} className={c.ok ? 'ok' : 'ko'}>
          <span aria-hidden="true">{c.ok ? '✓' : '!'}</span><div><strong>{c.nom}</strong><small>{c.detail}</small></div></li>)}</ul>
      </div>

      {raisons.length > 0 && <div><h3>Besoins non servis ({plan.non_servis.length})</h3>
        <ul className="controles">{raisons.map(([raison, g]) => <li key={raison} className="ko"><span aria-hidden="true">!</span>
          <div><strong>{g.n} × {raison}</strong><small>{[g.volume ? nombre(Math.round(g.volume * 10) / 10) + ' m³/jour' : '',
            g.tonnes ? nombre(Math.round(g.tonnes)) + ` t non collectées sur le cycle de ${plan.jours.length} jour(s)` : ''].filter(Boolean).join(' · ')}</small></div></li>)}</ul>
      </div>}
      <p className="note">Solveurs : placement {plan.solveurs.placement.join(', ')} · tournées {plan.solveurs.tournees.join(', ')}.
        Demande {plan.demande.methode === 'proxy_voirie' ? 'estimée à partir de la voirie résidentielle OSM'
          : `estimée à partir de ${plan.demande.batiments ? nombre(plan.demande.batiments) + ' bâtiments ' : 'du bâti '}Google Open Buildings`
            + (plan.demande.source_bati?.confiance_min != null ? ` (confiance ≥ ${String(plan.demande.source_bati.confiance_min).replace('.', ',')})` : '')}.</p>
      <div><h3>Données ouvertes</h3>
        <p className="note">Jeu GeoJSON du plan de référence (ODbL) : points, tournées, besoins non servis, demande par maille,
          arrondissements, signalements vérifiés, avec <code>datapackage.json</code> et LISEZMOI.</p>
        <p><a href="/api/export/jeu_ouvert.zip" download>Télécharger le jeu complet (.zip)</a>{' '}
          <a href="/api/export/datapackage.json" target="_blank" rel="noreferrer">Description des fichiers</a></p>
      </div>
    </>}
  </section>
}
