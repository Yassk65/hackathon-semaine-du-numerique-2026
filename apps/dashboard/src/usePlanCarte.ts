import { useEffect, useRef, useState } from 'react'
import { apiEvenements, apiPlan, type Plan } from './api'

const signature = (p: Plan) => JSON.stringify(p.surcharges ?? {})

async function enregistre(scenario: string, reglages: string, actif: () => boolean) {
  const liste = await apiPlan.liste()
  for (const entree of liste) {
    if (!actif()) return null
    if (entree.scenario !== scenario) continue
    // La liste donne les réglages de chaque plan : on ne télécharge (plusieurs Mo) que le plan qui correspond.
    if (entree.surcharges !== undefined && JSON.stringify(entree.surcharges ?? {}) !== reglages) continue
    const p = await apiPlan.parId(entree.id)
    if (signature(p) === reglages) return p
  }
  return null
}

export function usePlanCarte(scenario: string, reglages: string, pret: boolean, autorise: boolean,
  dernier: Plan | null, publier: (p: Plan) => void) {
  const [reference, setReference] = useState<Plan | null>(null)
  const [etat, setEtat] = useState({ cle: '', message: '', erreur: false })
  const [revision, relancer] = useState(0)
  const cle = JSON.stringify([scenario, reglages, revision])
  const suite = useRef(Promise.resolve())
  const courant = useRef(dernier)
  const temoin = useRef<Plan | null>(null)
  const traite = useRef('')
  useEffect(() => { courant.current = dernier }, [dernier])

  useEffect(() => {
    if (!pret) return
    let actif = true
    async function calculer() {
      if (!actif) return
      const initial = courant.current
      const modifie = scenario !== 'reference' || reglages !== '{}'
      setEtat({ cle, message: autorise ? 'Recalcul des tournées…' : 'Recherche du plan enregistré…', erreur: false })
      try {
        if (!temoin.current && modifie) {
          let ref = initial?.scenario === 'reference' && signature(initial) === '{}' ? initial
            : await enregistre('reference', '{}', () => actif)
          if (!actif) return
          if (!ref && autorise) ref = await apiEvenements.calculer('reference', {})
          if (!actif) return
          temoin.current = ref
          setReference(ref)
        }
        const reutiliser = !traite.current && revision === 0 && initial?.scenario === scenario && signature(initial) === reglages
        const p = reutiliser ? initial : autorise ? await apiEvenements.calculer(scenario, JSON.parse(reglages))
          : await enregistre(scenario, reglages, () => actif)
        if (!actif) return
        if (!p) throw new Error('Aucun plan enregistré pour ces réglages. Un compte de planification peut le calculer.')
        if (!modifie) { temoin.current = p; setReference(p) }
        traite.current = cle
        courant.current = p
        publier(p)
        setEtat({ cle, message: '', erreur: false })
      } catch (e) {
        if (actif) setEtat({ cle, message: e instanceof Error ? e.message : String(e), erreur: true })
      }
    }
    // Une seule demande à la fois. Un changement plus récent invalide la publication de la précédente.
    const timer = window.setTimeout(() => { suite.current = suite.current.then(calculer, calculer) }, 420)
    return () => { actif = false; clearTimeout(timer) }
  }, [cle, pret, scenario, reglages, autorise, publier, revision])

  const aJour = pret && etat.cle === cle && !etat.message && dernier?.scenario === scenario
  return { plan: aJour ? dernier : null, reference, erreur: etat.cle === cle && etat.erreur,
    message: etat.cle === cle ? etat.message : 'Chargement du plan…', relancer: () => relancer(n => n + 1) }
}
