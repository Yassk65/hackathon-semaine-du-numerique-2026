import type { Feature, FeatureCollection } from 'geojson'
import type { Plan, TourneePlan } from './api'
import { palette } from './couchesCarte'
import { arretLocal, nomZone, secteurDe } from './secteurs'
import { Icon, lib, nombre } from './ui'

function bilan(p: Plan, jour: number, zone?: Feature) {
  const t = p.jours[jour % Math.max(1, p.jours.length)]?.tournees ?? []
  const arrets = t.flatMap(v => v.arrets.filter(a => arretLocal(a, zone)))
  return {
    charge: arrets.reduce((s,a) => s + (a.charge_t ?? 0), 0),
    fin: Math.max(0, ...t.map(v => v.arrets.at(-1)?.arrivee_min ?? v.duree_h * 60)),
    cout: t.reduce((s,v) => s + v.cout_fcfa, 0), vehicules: new Set(t.map(v => v.camion)).size,
  }
}
function ecart(a: number, b: number) {
  const n = Math.round((b-a)*100)/100 || 0
  return (n > 0 ? '+' : '') + nombre(n)
}
function passages(p: Plan, jour: number, zone?: Feature) {
  const visites = new Map<string, { minute: number; lon: number; lat: number }>()
  for (const t of p.jours[jour % Math.max(1, p.jours.length)]?.tournees ?? []) {
    for (const a of t.arrets) {
      if ((a.type !== 'point' && a.type !== 'depotoir') || !arretLocal(a, zone)) continue
      const cle = a.type + '/' + a.nom
      if (a.arrivee_min < (visites.get(cle)?.minute ?? Infinity))
        visites.set(cle, { minute: a.arrivee_min, lon: a.lon, lat: a.lat })
    }
  }
  return visites
}
function Comparaison({ plan, reference, jour, zone, zones }: {
  plan: Plan; reference: Plan; jour: number; zone?: Feature; zones?: FeatureCollection
}) {
  const a = bilan(reference, jour, zone), b = bilan(plan, jour, zone)
  function besoins(p: Plan) {
    const groupes = new Map<string, number>()
    for (const n of p.non_servis) {
      const nom = n.zone || (n.lon != null && n.lat != null ? secteurDe(zones, n.lon, n.lat) : 'Secteur non renseigné')
      groupes.set(nom, (groupes.get(nom) ?? 0) + 1)
    }
    return groupes
  }
  const avant = besoins(reference), apres = besoins(plan)
  const noms = [...new Set([...avant.keys(), ...apres.keys()])].sort()
  const visitesAvant = passages(reference, jour, zone), visitesApres = passages(plan, jour, zone)
  const perdus = new Map<string, number>()
  let retardMax = 0, communs = 0
  for (const [id, arret] of visitesAvant) {
    const suivant = visitesApres.get(id)
    if (suivant) { communs++; retardMax = Math.max(retardMax, suivant.minute - arret.minute) }
    else {
      const nom = secteurDe(zones, arret.lon, arret.lat)
      perdus.set(nom, (perdus.get(nom) ?? 0) + 1)
    }
  }
  const lignes = [['Camions planifiés', a.vehicules, b.vehicules], ['Charge aux arrêts (t)', a.charge, b.charge],
    ['Dernier retour (min après départ)', a.fin, b.fin], ['Coût des tournées (FCFA)', a.cout, b.cout]] as const
  return <details className="comparaison-carte"><summary>Comparer avec la référence · {ecart(a.cout,b.cout)} FCFA sur les tournées du jour</summary>
    <p>Jour {jour+1} · {zone ? nomZone(zone) : 'Toute la commune'} · Référence n° {reference.id} et plan n° {plan.id}</p>
    <table><thead><tr><th>Indicateur</th><th>Référence</th><th>Scénario</th><th>Écart</th></tr></thead>
      <tbody>{lignes.map(([nom,x,y]) => <tr key={nom}><th>{nom}</th><td>{nombre(x)}</td><td>{nombre(y)}</td>
        <td>{ecart(x,y)}</td></tr>)}</tbody></table>
    {zone && <small>Coût et retour au garage des tournées entières qui desservent cet arrondissement.</small>}
    {communs > 0 && <p>Retard maximal du premier passage aux {nombre(communs)} sites toujours desservis · {nombre(Math.round(retardMax))} min</p>}
    {perdus.size > 0 && <><h3>Sites sans passage ce jour par rapport à la référence</h3>
      <ul>{[...perdus].map(([nom, n]) => <li key={nom}>{nom} · {nombre(n)}</li>)}</ul></>}
    <h3>Besoins non servis sur le cycle</h3>
    {noms.length ? <ul>{noms.map(nom => <li key={nom}><span>{nom}</span> {avant.get(nom) ?? 0} → {apres.get(nom) ?? 0}</li>)}</ul>
      : <p>Aucun besoin non servi dans les deux plans.</p>}
  </details>
}

interface Props {
  zones?: FeatureCollection; secteur: string; choisirSecteur: (s: string) => void
  plan: Plan | null; reference: Plan | null; jour: number; tournee?: TourneePlan; scenario: string
  modifie: boolean; message: string; erreur: boolean; relancer: () => void
  retablir?: () => void; incident?: string; injecter: () => void; indisponibles: string[]
  changements: string[]
}
export function SituationCarte({zones, secteur, choisirSecteur, plan, reference, jour, tournee,
  scenario, modifie, message, erreur, relancer, retablir, incident, injecter, indisponibles, changements}: Props) {
  const zone = zones?.features.find(f => nomZone(f) === secteur)
  const t = plan?.jours.find(j => j.jour === jour)?.tournees ?? []
  const valeurs = [
    ['Camions', plan ? new Set(t.map(v => v.camion)).size : undefined, 'Planifiés · jour ' + (jour+1), palette.itineraire],
    ['Coût du jour', plan ? t.reduce((s,v) => s+v.cout_fcfa,0) : undefined, 'FCFA · tournées du secteur', palette.itineraire],
    ['Arrêts', plan ? tournee?.arrets.filter(a => arretLocal(a, zone)).length ?? 0 : undefined, 'Tournée sélectionnée', palette.actif],
  ] as const
  return <section className="situation-carte" aria-label="Situation opérationnelle">
    <div className="situation-ligne"><label className="filtre-secteur"><Icon name="zone" /><select aria-label="Arrondissement de la carte" value={secteur}
      onChange={e => choisirSecteur(e.target.value)}><option value="">Toute la commune</option>{zones?.features.map(f =>
        <option key={nomZone(f)} value={nomZone(f)}>{nomZone(f)}</option>)}</select></label>
      <dl className="situation-kpi">{valeurs.map(([nom,n,detail,couleur]) => <div key={nom} style={{borderColor:couleur}}>
        <dt>{nom}</dt><dd>{n == null ? '—' : nombre(n)}</dd><small>{detail}</small></div>)}</dl></div>
    <div className="situation-etat"><strong>{lib(scenario)}</strong>
      {modifie && <span className="badge provisoire">Scénario modifié</span>}
      <span role="status">{message || (plan && 'Tournées calculées')}</span>
      {erreur && <button onClick={relancer}>Réessayer</button>}
      {incident && <button disabled={!plan} title={'Simuler l’indisponibilité de ' + incident} className="primary" onClick={injecter}>Simuler la panne de {lib(incident)}</button>}
      {retablir && <button onClick={retablir}>Rétablir la flotte du scénario</button>}
      {!!changements.length && <details><summary>Paramètres modifiés</summary><p>{changements.join(' · ')}</p></details>}
      {indisponibles.length === 1 && <span>{lib(indisponibles[0])} indisponible</span>}
      {indisponibles.length > 1 && <details><summary>{indisponibles.length} camions indisponibles</summary>
        <p>{indisponibles.map(lib).join(' · ')}</p></details>}
    </div>
    {modifie && reference && plan && <>
      <p className="bilan-flotte"><strong>Flotte disponible dans la commune</strong> {nombre(reference.indicateurs.camions_disponibles)} camions en référence · {nombre(plan.indicateurs.camions_disponibles)} dans ce scénario.</p>
      <Comparaison plan={plan} reference={reference} jour={jour} zone={zone} zones={zones} /></>}
    {modifie && !reference && plan && <small>Comparaison indisponible · aucun plan de référence enregistré.</small>}
  </section>
}
