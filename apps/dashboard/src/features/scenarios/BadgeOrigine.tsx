import type { Origine } from './types'

const LIBELLES: Record<Origine, string> = { terrain: 'Terrain', estimee: 'Estimée', synthetique: 'Synthétique' }

/** Badge d'origine obligatoire : aucune donnée synthétique ou estimée ne s'affiche sans lui. */
export function BadgeOrigine({ origine }: { origine: Origine }) {
  return <span className={'badge ' + origine} title={origine === 'synthetique' ? 'Données fictives de démonstration'
    : origine === 'estimee' ? 'Valeur calculée par le modèle, pas une mesure' : 'Observation de terrain vérifiée'}>{LIBELLES[origine]}</span>
}
