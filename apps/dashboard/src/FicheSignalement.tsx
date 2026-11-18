import { useCallback } from 'react'
import { api, type Plan, type Signalement } from './api'
import { Badge, date, lib, nombre, useResource } from './ui'

import { PhotoSignalement } from './PhotoSignalement'

export function FicheSignalement({ dossier: d, plan, fermer, voisins, choisir, file, secteur }: {
  dossier: Signalement; plan: Plan | null; fermer: () => void; voisins: Signalement[]; choisir: (id: string) => void
  file: Signalement[]
  secteur: string
}) {
  const historique = useResource(d.id, useCallback(() => api.historique(d.id), [d.id]))
  const decision = historique.data?.at(-1)
  const rang = d.statut === 'a_verifier' && d.score_priorite !== null
    ? 1 + file.filter(s => (s.score_priorite ?? 0) > d.score_priorite!).length : null
  const passages = plan?.jours.flatMap(j => j.tournees.flatMap(t => t.arrets.some(a =>
    a.type === 'depotoir' && a.nom === 'D-' + d.id.slice(0, 8))
    ? ['Jour ' + (j.jour + 1) + ' · ' + lib(t.camion)] : [])) ?? []
  return <aside className="fiche-carte panel" aria-label="Fiche du signalement">
    <header className="between"><div><small>{d.statut === 'confirme' ? 'Dépotoir confirmé' : 'Signalement'}</small>
      <h2>{lib(d.type_depot)}</h2><small>Dossier {d.id.slice(0,8)}</small></div><button onClick={fermer} aria-label="Fermer la fiche">×</button></header>
    {voisins.length > 1 && <label>Dossiers à cet emplacement<select value={d.id} onChange={e => choisir(e.target.value)}>
      {voisins.map(v => <option key={v.id} value={v.id}>{lib(v.type_depot)} · {v.id.slice(0, 8)}</option>)}</select></label>}
    <div className="fiche-badges"><Badge value={d.statut} /><Badge value={d.origine} /></div>
    {d.photo && <PhotoSignalement key={d.id} id={d.id} />}
    <dl><dt>Secteur</dt><dd>{secteur}</dd><dt>Vérification</dt><dd>{d.statut === 'a_verifier' ? 'En attente' : lib(d.statut)}</dd>
      <dt>Volume estimé</dt><dd>{nombre(d.volume_m3)} m³ · {lib(d.volume)}</dd>
      <dt>Priorité Laabal</dt><dd>{rang !== null
        ? rang <= Math.ceil(file.length / 4) ? 'Élevée' : rang <= Math.ceil(file.length * 0.75) ? 'Intermédiaire' : 'Faible'
        : d.score_priorite == null ? 'Non évaluée' : 'Score ' + nombre(d.score_priorite)}
        {rang !== null && <small>Rang {nombre(rang)} / {nombre(file.length)} · quart supérieur prioritaire</small>}</dd></dl>
    {d.statut === 'a_verifier' && <a className="button primary dossier-action" href={'#file-laabal/' + d.id}>Ouvrir dans la file de vérification</a>}
    <details><summary>Voir la fiche complète</summary>
    <dl><dt>Identifiant</dt><dd className="fiche-id">{d.id}</dd><dt>Type de dépôt</dt><dd>{lib(d.type_depot)}</dd>
      <dt>Date du relevé</dt><dd>{date(d.cree_le)}</dd>
      <dt>Équipe de collecte du relevé</dt><dd>{d.equipe || 'Non renseignée'}</dd>
      <dt>Passage prévu au plan</dt><dd>{passages.join(' / ') || 'Aucun passage associé'}</dd>
      <dt>Date d’enlèvement effectif</dt><dd>Non renseignée</dd>
      <dt>Dernière décision</dt><dd>{decision ? lib(decision.decision) + ' · ' + decision.equipe + ' · ' + date(decision.decide_le)
        : historique.error ? 'Historique indisponible' : historique.data ? 'Aucune décision' : 'Chargement…'}</dd>
    </dl>
    {d.motifs.map(m => <p key={m.code}>{m.message}</p>)}
    {!d.photo && <p>Aucune photographie reçue.</p>}
    </details>
  </aside>
}
