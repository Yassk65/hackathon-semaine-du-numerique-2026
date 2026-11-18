import { chaleur, palette } from './couchesCarte'
import type { CouchesPlan } from './Carte'
import { Icon } from './ui'

export function LegendeCarte({ signalements, densite, archives, couches, limites, camion, routesFermees, quartiers }: {
  signalements: boolean; densite: boolean; archives: boolean; couches?: CouchesPlan; limites: boolean
  camion: boolean; routesFermees: boolean; quartiers: boolean
}) {
  function repere(nom: string, couleur: string, forme = 'point', symbole = '') {
    return <li><i className={'repere ' + forme} style={{ color: couleur }}>{symbole}</i>{nom}</li>
  }
  return <details className="legende-carte panel">
    <summary><Icon name="layers" />Légende cartographique</summary>
    <ul>
      {signalements && (densite ? <li className="echelle-chaleur"><b>Concentration des signalements</b>
        <i style={{ background: 'linear-gradient(90deg,' + chaleur.join(',') + ')' }} /><span>Faible</span><span>Forte</span></li> : <>
        {repere('Dépotoir confirmé', palette.depotoir)}
        {repere('Dépotoirs confirmés groupés', palette.depotoir, 'groupe', '3')}
        {repere('Signalement à instruire', palette.signalement)}
        {archives && repere('Rejeté ou fusionné', palette.archive)}
        {repere('Signalements groupés', palette.groupe, 'groupe', '3')}
      </>)}
      {couches?.points && <>{repere('Point de collecte', palette.collecte)}
        {repere('Points de collecte groupés', palette.collecte, 'groupe', '3')}</>}
      {couches?.nonServis && repere('Besoin non servi', palette.besoin, 'anneau')}
      {couches?.tournees && <>{repere('Itinéraire planifié', palette.itineraire, 'trait')}
        {repere('Garage ou décharge', palette.site)}</>}
      {camion && <>{repere('Itinéraire suivi', palette.actif, 'trait')}
        <li><Icon name="camion" />Camion simulé</li></>}
      {limites && repere('Limite d’arrondissement', '#526358', 'limite')}
      {routesFermees && repere('Fermeture de voie', '#b91c1c', 'limite')}
      {quartiers && repere('Quartier ajouté ou en saisie', '#b45309', 'limite')}
    </ul>
  </details>
}
