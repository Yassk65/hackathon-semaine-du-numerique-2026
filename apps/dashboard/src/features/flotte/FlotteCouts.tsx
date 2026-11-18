import { useEffect, useMemo, useState } from 'react'
import { reserveA, usePeut } from '../../session'
import { Badge, date, Etat, lib, nombre } from '../../ui'
import './flotte.css'

interface TypeCamion { type: string; nombre: number; en_panne: number; capacite_t: number; cout_km_fcfa: number; cout_jour_fcfa: number }
interface Flotte {
  types: TypeCamion[]; taux_panne_journalier: number; heures_service: number; vitesse_moyenne_kmh: number
  duree_service_point_min: number; duree_dechargement_min: number; location_capacite_t: number; location_cout_jour_fcfa: number
}
interface Valeurs { flotte: Flotte; budget: { mensuel_fcfa: number } }
interface Champ { unite: string; source: string; statut: 'provisoire' | 'confirme'; description: string }
interface Historique { date: string; auteur: string; action: string; motif: string; differences: { chemin: string; avant: unknown; apres: unknown }[] }
interface Vue {
  valeurs: Valeurs; hypotheses: Valeurs; confirmes: string[]; confirmables: string[]; modifie: boolean
  champs: Record<string, Champ>; historique: Historique[]
}

async function appel(methode: 'GET' | 'PUT' | 'DELETE', corps?: unknown, requete = ''): Promise<Vue> {
  const r = await fetch('/api/parametres/reglages' + requete, { method: methode,
    headers: corps ? { 'Content-Type': 'application/json' } : undefined, body: corps ? JSON.stringify(corps) : undefined })
  const json = await r.json().catch(() => null)
  if (!r.ok) throw new Error(typeof json?.detail === 'string' ? json.detail : `HTTP ${r.status}`)
  return json as Vue
}

const COLONNES: { cle: keyof TypeCamion; titre: string; unite: string; pas: number; min: number }[] = [
  { cle: 'nombre', titre: 'En flotte', unite: 'camions', pas: 1, min: 0 },
  { cle: 'en_panne', titre: 'En panne', unite: 'camions', pas: 1, min: 0 },
  { cle: 'capacite_t', titre: 'Capacité', unite: 't', pas: 0.5, min: 0.5 },
  { cle: 'cout_km_fcfa', titre: 'Coût kilométrique', unite: 'FCFA/km', pas: 10, min: 0 },
  { cle: 'cout_jour_fcfa', titre: 'Coût fixe journalier', unite: 'FCFA/jour', pas: 1000, min: 0 },
]
const EXPLOITATION: { cle: keyof Flotte; titre: string; unite: string; pas: number; facteur?: number }[] = [
  { cle: 'heures_service', titre: 'Durée de travail', unite: 'h/jour', pas: 0.5 },
  { cle: 'vitesse_moyenne_kmh', titre: 'Vitesse moyenne en ville', unite: 'km/h', pas: 1 },
  { cle: 'duree_service_point_min', titre: 'Temps de chargement par point', unite: 'min', pas: 1 },
  { cle: 'duree_dechargement_min', titre: 'Temps de déchargement au CTVD', unite: 'min', pas: 1 },
  { cle: 'taux_panne_journalier', titre: 'Probabilité de panne', unite: '% par jour', pas: 0.5, facteur: 100 },
  { cle: 'location_capacite_t', titre: 'Camion de location : capacité', unite: 't', pas: 0.5 },
  { cle: 'location_cout_jour_fcfa', titre: 'Camion de location : coût', unite: 'FCFA/jour', pas: 5000 },
]
const GROUPES_CONFIRMATION: { chemin: string; libelle: string }[] = [
  { chemin: 'flotte.types', libelle: 'Flotte, capacités et tarifs des camions' },
  { chemin: 'flotte.heures_service', libelle: 'Durée de travail' },
  { chemin: 'flotte.vitesse_moyenne_kmh', libelle: 'Vitesse moyenne' },
  { chemin: 'flotte.taux_panne_journalier', libelle: 'Probabilité de panne' },
  { chemin: 'budget.mensuel_fcfa', libelle: 'Budget mensuel' },
]

const egal = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

/** Flotte et coûts : hypothèses de base.yaml modifiables, validées, tracées et confirmables par la mairie. */
export function FlotteCouts() {
  const peut = usePeut('planifier')
  const [vue, setVue] = useState<Vue | null>(null)
  const [brouillon, setBrouillon] = useState<Valeurs | null>(null)
  const [confirmes, setConfirmes] = useState<string[]>([])
  const [motif, setMotif] = useState('')
  const [etat, setEtat] = useState<{ type: 'ok' | 'erreur' | 'info'; texte: string } | null>(null)
  const [enCours, setEnCours] = useState(false)
  const [erreur, setErreur] = useState('')

  function appliquer(v: Vue) {
    setVue(v); setBrouillon(structuredClone(v.valeurs)); setConfirmes(v.confirmes.filter(c => v.confirmables.includes(c)))
  }
  useEffect(() => { appel('GET').then(appliquer).catch(e => setErreur(String(e.message ?? e))) }, [])

  const modifie = !!vue && !!brouillon && (!egal(brouillon, vue.valeurs) || !egal([...confirmes].sort(),
    vue.confirmes.filter(c => vue.confirmables.includes(c)).sort()))
  const estim = useMemo(() => {
    if (!brouillon) return null
    const dispo = brouillon.flotte.types.reduce((s, t) => s + Math.max(0, t.nombre - t.en_panne), 0)
    const fixe = brouillon.flotte.types.reduce((s, t) => s + Math.max(0, t.nombre - t.en_panne) * t.cout_jour_fcfa, 0)
    const capacite = brouillon.flotte.types.reduce((s, t) => s + Math.max(0, t.nombre - t.en_panne) * t.capacite_t, 0)
    return { dispo, fixe, capacite }
  }, [brouillon])
  const incoherences = useMemo(() => brouillon?.flotte.types.flatMap(t =>
    t.en_panne > t.nombre ? [`${lib(t.type)} : plus de camions en panne (${t.en_panne}) que dans la flotte (${t.nombre}).`] : []) ?? [], [brouillon])

  if (erreur) return <div className="page"><Etat error={erreur} /></div>
  if (!vue || !brouillon || !estim) return <div className="page"><Etat loading /></div>

  const statut = (chemin: string) => confirmes.includes(chemin) ? 'confirme' : 'provisoire'
  const hypothese = (v: unknown, h: unknown) => !egal(v, h) && <small className="hypothese">hypothèse : {nombre(Number(h))}</small>
  function changerType(i: number, cle: keyof TypeCamion, valeur: number) {
    setBrouillon(b => b && { ...b, flotte: { ...b.flotte, types: b.flotte.types.map((t, k) => k === i ? { ...t, [cle]: valeur } : t) } })
  }
  async function enregistrer() {
    setEnCours(true); setEtat(null)
    try {
      appliquer(await appel('PUT', { flotte: brouillon!.flotte, budget: brouillon!.budget, confirmes, motif }))
      setMotif('')
      setEtat({ type: 'ok', texte: 'Réglages enregistrés et tracés. Recalculez le plan pour qu’il les prenne en compte.' })
    } catch (e) { setEtat({ type: 'erreur', texte: e instanceof Error ? e.message : String(e) }) }
    finally { setEnCours(false) }
  }
  async function revenir() {
    if (!window.confirm('Revenir aux hypothèses de base.yaml ? Les valeurs saisies seront retirées (l’opération reste tracée).')) return
    setEnCours(true)
    try { appliquer(await appel('DELETE', undefined, '?motif=' + encodeURIComponent(motif || 'Retour aux hypothèses')))
      setEtat({ type: 'info', texte: 'Hypothèses de base rétablies. Recalculez le plan.' }) }
    catch (e) { setEtat({ type: 'erreur', texte: String(e) }) } finally { setEnCours(false) }
  }
  async function recalculer() {
    setEnCours(true)
    setEtat({ type: 'info', texte: 'Recalcul du plan de référence en cours (≈ 20 s)…' })
    try {
      const r = await fetch('/api/plan/calculer', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ scenario: 'reference' }) })
      if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `HTTP ${r.status}`)
      window.location.hash = '#tournees'
      window.location.reload()
    } catch (e) { setEtat({ type: 'erreur', texte: String(e instanceof Error ? e.message : e) }); setEnCours(false) }
  }

  const nbConfirmes = GROUPES_CONFIRMATION.filter(g => confirmes.includes(g.chemin)).length
  return <div className="page flotte-page">
    <header><h1>Flotte et coûts</h1>
      <p>Moyens de collecte et tarifs utilisés par le planificateur et la simulation. Les valeurs de départ sont des
        <b> hypothèses</b> (params/base.yaml) ; la mairie peut les remplacer par ses chiffres et les marquer comme confirmées.
        Chaque modification est validée puis tracée.</p></header>

    {!peut && <p className="notice">{reserveA('planifier')} : vous pouvez consulter les valeurs, pas les modifier.</p>}
    <div className="flotte-etat">
      <span className={'badge ' + (vue.modifie ? 'confirme' : 'provisoire')}>{vue.modifie ? 'Réglages de la mairie actifs' : 'Hypothèses de départ'}</span>
      <span>{nbConfirmes} / {GROUPES_CONFIRMATION.length} groupes de valeurs confirmés par la mairie</span>
    </div>

    <section className="panel flotte-bloc"><div className="panel-head"><h2>Camions</h2><Badge value={statut('flotte.types')} /></div>
      <div className="table-scroll"><table className="flotte-table"><thead><tr><th>Type</th>
        {COLONNES.map(c => <th key={c.cle}>{c.titre}<small>{c.unite}</small></th>)}<th>Disponibles</th></tr></thead>
        <tbody>{brouillon.flotte.types.map((t, i) => {
          const h = vue.hypotheses.flotte.types.find(x => x.type === t.type)
          return <tr key={t.type}><td><strong>{lib(t.type)}</strong></td>
            {COLONNES.map(c => <td key={c.cle} className={h && h[c.cle] !== t[c.cle] ? 'modifie' : ''}>
              <input type="number" min={c.min} step={c.pas} value={t[c.cle] as number} disabled={!peut}
                aria-label={`${lib(t.type)} · ${c.titre} (${c.unite})`} onChange={e => changerType(i, c.cle, Number(e.target.value))} />
              {h && hypothese(t[c.cle], h[c.cle])}</td>)}
            <td><b>{Math.max(0, t.nombre - t.en_panne)}</b></td></tr>
        })}</tbody></table></div>
      <div className="flotte-estimation">
        <div><b>{estim.dispo}</b><span>camions disponibles</span></div>
        <div><b>{nombre(estim.capacite)} t</b><span>capacité par voyage (toute la flotte)</span></div>
        <div><b>{nombre(estim.fixe)} FCFA</b><span>coût fixe si tous roulent (par jour)</span></div>
        <div className={estim.fixe * 30 > brouillon.budget.mensuel_fcfa ? 'alerte' : ''}><b>{nombre(Math.round(estim.fixe * 30 / 1e6 * 10) / 10)} M</b>
          <span>coût fixe mensuel · budget {nombre(Math.round(brouillon.budget.mensuel_fcfa / 1e6))} M</span></div>
      </div>
      <small className="note">Le coût réel d'un plan = coût fixe des camions effectivement engagés + km parcourus × coût kilométrique.</small>
    </section>

    <section className="panel flotte-bloc"><div className="panel-head"><h2>Exploitation</h2></div>
      <div className="flotte-grille">{EXPLOITATION.map(c => {
        const f = c.facteur ?? 1
        const v = brouillon.flotte[c.cle] as number, h = vue.hypotheses.flotte[c.cle] as number
        return <label key={c.cle} className={v !== h ? 'modifie' : ''}><span>{c.titre} <Badge value={statut('flotte.' + c.cle)} /></span>
          <span className="champ"><input type="number" step={c.pas} min={0} value={Number((v * f).toFixed(4))} disabled={!peut}
            onChange={e => setBrouillon(b => b && { ...b, flotte: { ...b.flotte, [c.cle]: Number(e.target.value) / f } })} /><em>{c.unite}</em></span>
          {v !== h && <small className="hypothese">hypothèse : {nombre(h * f)} {c.unite}</small>}</label>
      })}</div>
    </section>

    <section className="panel flotte-bloc"><div className="panel-head"><h2>Budget</h2><Badge value={statut('budget.mensuel_fcfa')} /></div>
      <label className={'flotte-budget' + (brouillon.budget.mensuel_fcfa !== vue.hypotheses.budget.mensuel_fcfa ? ' modifie' : '')}>
        <span>Budget mensuel de la collecte</span>
        <span className="champ"><input type="number" min={1} step={1000000} value={brouillon.budget.mensuel_fcfa} disabled={!peut}
          onChange={e => setBrouillon(b => b && { ...b, budget: { mensuel_fcfa: Number(e.target.value) } })} /><em>FCFA/mois</em></span>
        {hypothese(brouillon.budget.mensuel_fcfa, vue.hypotheses.budget.mensuel_fcfa)}</label>
    </section>

    <section className="panel flotte-bloc"><div className="panel-head"><h2>Validation par la mairie</h2></div>
      <p className="note">Cochez les valeurs vérifiées avec les services municipaux : elles passent du statut « provisoire » à « confirmé »
        partout (inventaire des paramètres, rapport, plans imprimables).</p>
      <div className="flotte-confirmations">{GROUPES_CONFIRMATION.map(g => <label key={g.chemin}>
        <input type="checkbox" checked={confirmes.includes(g.chemin)} disabled={!peut}
          onChange={e => setConfirmes(c => e.target.checked ? [...c, g.chemin] : c.filter(x => x !== g.chemin))} />{g.libelle}</label>)}</div>
      {peut && <>
        <label className="flotte-motif">Motif de la modification (obligatoire)
          <input value={motif} maxLength={200} placeholder="Ex. : flotte réelle transmise par la Direction de la propreté, 18/11/2026"
            onChange={e => setMotif(e.target.value)} /></label>
        {incoherences.map(t => <p key={t} className="notice error">{t}</p>)}
        <div className="actions">
          <button className="primary" disabled={!modifie || motif.trim().length < 3 || enCours || incoherences.length > 0} onClick={() => void enregistrer()}>Enregistrer les réglages</button>
          <button disabled={!modifie || enCours} onClick={() => appliquer(vue)}>Annuler les modifications</button>
          <button disabled={!vue.modifie || enCours} onClick={() => void revenir()}>Revenir aux hypothèses</button>
          <button disabled={enCours || modifie} title={modifie ? 'Enregistrez d’abord vos modifications' : undefined} onClick={() => void recalculer()}>Recalculer le plan avec ces valeurs</button>
        </div></>}
      {etat && <p className={'notice' + (etat.type === 'erreur' ? ' error' : '')} role="status" style={{ whiteSpace: 'pre-line' }}>{etat.texte}</p>}
    </section>

    <section className="panel flotte-bloc"><div className="panel-head"><h2>Historique des modifications</h2></div>
      {!vue.historique.length ? <p className="empty">Aucune modification : les hypothèses de départ s'appliquent.</p> :
        <div className="table-scroll"><table><thead><tr><th>Date</th><th>Auteur</th><th>Action</th><th>Motif</th><th>Changements</th></tr></thead>
          <tbody>{vue.historique.map((h, i) => <tr key={i}><td className="nowrap">{date(h.date)}</td><td>{h.auteur}</td><td>{h.action}</td><td>{h.motif}</td>
            <td>{h.differences.length ? <ul className="flotte-diff">{h.differences.slice(0, 8).map(d => <li key={d.chemin}><code>{d.chemin}</code> :
              {' '}{typeof d.avant === 'object' ? '…' : String(d.avant)} → {typeof d.apres === 'object' ? '…' : String(d.apres)}</li>)}</ul> : '—'}</td></tr>)}</tbody></table></div>}
    </section>
  </div>
}
