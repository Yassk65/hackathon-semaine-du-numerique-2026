import type { Evenement, ParametresSimulation, TypeEvenement } from './types'
import { BadgeOrigine } from './BadgeOrigine'

interface Props {
  zones: string[]
  parametres: ParametresSimulation
  provisoires: (keyof ParametresSimulation)[]
  evenements: Evenement[]
  enCours: boolean
  dureeDernierCalcul: number | null
  peutFiger: boolean
  origineEntree: 'terrain' | 'estimee' | 'synthetique'
  changerZone: (zone: string) => void
  changer: (p: ParametresSimulation) => void
  changerEvenements: (e: Evenement[]) => void
  lancer: () => void
  figer: () => void
}

const EVENEMENTS_PAR_DEFAUT: Record<TypeEvenement, Evenement> = {
  panne: { type: 'panne', jour: 10, camions: 1, duree_jours: 7 },
  pluies: { type: 'pluies', jour: 20, fin: 60, hausse_volumes: 0.15, baisse_vitesse: 0.25, part_points_inaccessibles: 0.15 },
  nouveau_quartier: { type: 'nouveau_quartier', jour: 30, nom: 'Nouveau quartier', population: 30000, polygone: null,
    distance_point_m: 600, point_dedie: true },
  budget: { type: 'budget', jour: 45, facteur: 0.75, camions_retires: 1 },
}
const LIBELLES: Record<TypeEvenement, string> = {
  panne: 'Panne de camion', pluies: 'Saison des pluies', nouveau_quartier: 'Nouveau quartier', budget: 'Coupe budgétaire / flotte réduite',
}

/** Panneau latéral : zone, paramètres clés (curseurs + champs), événements dynamiques, calcul et figeage du scénario B. */
export function ScenarioControlPanel(props: Props) {
  const { parametres: p, changer, evenements, changerEvenements, provisoires } = props
  const provisoire = (cle: keyof ParametresSimulation) => provisoires.includes(cle)
  const regler = <K extends keyof ParametresSimulation>(cle: K, v: ParametresSimulation[K]) => changer({ ...p, [cle]: v })
  const actif = (t: TypeEvenement) => evenements.find(e => e.type === t)
  const basculer = (t: TypeEvenement) => changerEvenements(actif(t) ? evenements.filter(e => e.type !== t) : [...evenements, EVENEMENTS_PAR_DEFAUT[t]])
  const modifier = (t: TypeEvenement, patch: Partial<Evenement>) =>
    changerEvenements(evenements.map(e => e.type === t ? { ...e, ...patch } as Evenement : e))

  const curseur = (cle: keyof ParametresSimulation, libelle: string, min: number, max: number, pas: number,
    valeur: number, afficher: (v: number) => string, ecrire: (v: number) => void) =>
    <label className={'scn-param' + (provisoire(cle) ? ' provisoire' : '')} key={cle}>
      <span>{libelle}{provisoire(cle) && <em title="Hypothèse de départ : à confirmer avec la mairie"> · à confirmer avec la mairie</em>}</span>
      <div className="scn-curseur">
        <input type="range" min={min} max={max} step={pas} value={valeur} onChange={e => ecrire(Number(e.target.value))} aria-label={libelle} />
        <input type="number" min={min} max={max} step={pas} value={Number(valeur.toFixed(4))} onChange={e => ecrire(Number(e.target.value))}
          aria-label={libelle + ' (valeur)'} />
      </div>
      <small>{afficher(valeur)}</small>
    </label>

  const fmt = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 }).format
  return <aside className="scn-panneau panel" aria-label="Paramètres du scénario">
    <h2>Scénario actif (A)</h2>
    <label className="scn-param"><span>Arrondissement</span>
      <select value={p.arrondissement} onChange={e => props.changerZone(e.target.value)}>
        {props.zones.map(z => <option key={z}>{z}</option>)}</select>
      <small>Données d'entrée <BadgeOrigine origine={props.origineEntree} /></small></label>

    <h3>Paramètres clés</h3>
    {curseur('population', 'Population', 10000, 3000000, 5000, p.population ?? 0, v => fmt(v) + ' hab.', v => regler('population', v))}
    {curseur('taux_abonnement', "Taux d'abonnement", 0, 100, 1, p.taux_abonnement * 100, v => fmt(v) + ' %', v => regler('taux_abonnement', v / 100))}
    {curseur('prix_abonnement_fcfa', "Tarif de l'abonnement", 0, 5000, 100, p.prix_abonnement_fcfa, v => fmt(v) + ' FCFA/mois', v => regler('prix_abonnement_fcfa', v))}
    {curseur('nb_camions', 'Camions affectés', 0, 40, 1, p.nb_camions ?? 0, v => fmt(v) + ' camion(s)', v => regler('nb_camions', v))}
    {curseur('frequence_passage_jours', 'Fréquence de passage', 1, 7, 0.5, p.frequence_passage_jours, v => 'tous les ' + fmt(v) + ' j', v => regler('frequence_passage_jours', v))}
    {curseur('budget_mensuel_fcfa', 'Budget mensuel', 1000000, 500000000, 1000000, p.budget_mensuel_fcfa ?? 0, v => fmt(v / 1e6) + ' M FCFA', v => regler('budget_mensuel_fcfa', v))}
    {curseur('renfort_laabal', 'Renfort Laabal', 0, 2, 0.1, p.renfort_laabal, v => '+' + fmt(v * 100) + ' % de capacité', v => regler('renfort_laabal', v))}
    <label className="scn-case"><input type="checkbox" checked={p.location_active} onChange={e => regler('location_active', e.target.checked)} />
      La mairie peut louer des camions si des points saturent</label>
    <div className="scn-ligne">
      <label>Horizon<select value={p.duree_jours} onChange={e => regler('duree_jours', Number(e.target.value))}>
        {[30, 60, 90, 180].map(j => <option key={j} value={j}>{j} jours</option>)}</select></label>
      <label>Répétitions<input type="number" min={1} max={20} value={p.repetitions} onChange={e => regler('repetitions', Number(e.target.value))} /></label>
      <label>Graine<input type="number" value={p.graine} onChange={e => regler('graine', Number(e.target.value))} /></label>
    </div>

    <h3>Événements dynamiques</h3>
    {(Object.keys(LIBELLES) as TypeEvenement[]).map(t => {
      const e = actif(t)
      return <div className={'scn-evt' + (e ? ' actif' : '')} key={t}>
        <label className="scn-case"><input type="checkbox" checked={!!e} onChange={() => basculer(t)} />{LIBELLES[t]}</label>
        {e && <div className="scn-ligne">
          <label>Jour<input type="number" min={1} max={p.duree_jours} value={e.jour} onChange={x => modifier(t, { jour: Number(x.target.value) })} /></label>
          {e.type === 'panne' && <>
            <label>Camions<input type="number" min={1} value={e.camions} onChange={x => modifier(t, { camions: Number(x.target.value) })} /></label>
            <label>Durée (j)<input type="number" min={1} value={e.duree_jours} onChange={x => modifier(t, { duree_jours: Number(x.target.value) })} /></label></>}
          {e.type === 'pluies' && <>
            <label>Fin (jour)<input type="number" min={e.jour} value={e.fin ?? p.duree_jours} onChange={x => modifier(t, { fin: Number(x.target.value) })} /></label>
            <label>Vitesse −%<input type="number" min={0} max={90} value={Math.round(e.baisse_vitesse * 100)} onChange={x => modifier(t, { baisse_vitesse: Number(x.target.value) / 100 })} /></label>
            <label>Points inaccessibles %<input type="number" min={0} max={100} value={Math.round(e.part_points_inaccessibles * 100)} onChange={x => modifier(t, { part_points_inaccessibles: Number(x.target.value) / 100 })} /></label></>}
          {e.type === 'nouveau_quartier' && <>
            <label>Population<input type="number" min={1000} step={1000} value={e.population} onChange={x => modifier(t, { population: Number(x.target.value) })} /></label>
            <label className="scn-case"><input type="checkbox" checked={e.point_dedie} onChange={x => modifier(t, { point_dedie: x.target.checked })} />Point dédié</label></>}
          {e.type === 'budget' && <>
            <label>Budget ×<input type="number" min={0.1} max={2} step={0.05} value={e.facteur} onChange={x => modifier(t, { facteur: Number(x.target.value) })} /></label>
            <label>Camions retirés<input type="number" min={0} value={e.camions_retires} onChange={x => modifier(t, { camions_retires: Number(x.target.value) })} /></label></>}
        </div>}
      </div>
    })}

    <div className="scn-actions">
      <button className="primary wide" disabled={props.enCours} onClick={props.lancer} aria-busy={props.enCours}>
        {props.enCours ? 'Calcul en cours…' : 'Lancer le calcul'}</button>
      {props.dureeDernierCalcul !== null && <small className={props.dureeDernierCalcul < 30 ? 'ok' : 'ko'}>
        Calculé en {fmt(props.dureeDernierCalcul)} s {props.dureeDernierCalcul < 30 ? '(< 30 s)' : '(> 30 s)'}</small>}
      <button className="wide" disabled={!props.peutFiger} onClick={props.figer}>Figer comme scénario de référence (B)</button>
    </div>
  </aside>
}
