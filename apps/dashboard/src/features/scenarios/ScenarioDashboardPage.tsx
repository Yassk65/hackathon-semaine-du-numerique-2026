import { useCallback, useEffect, useState } from 'react'
import { ScenarioControlPanel } from './ScenarioControlPanel'
import { ScenarioComparisonView } from './ScenarioComparisonView'
import { apiScenarios, DEFAUTS_FACTICES, simulationFactice } from './donnees'
import type { DefautsZone, Evenement, ParametresSimulation, ScenarioCalcule } from './types'
import './scenarios.css'

/** Tableau de simulation et de comparaison de scénarios (moteur Mesa). Démontrable même API arrêtée (jeu factice). */
export function ScenarioDashboardPage() {
  const [defauts, setDefauts] = useState<DefautsZone | null>(null)
  const [horsLigne, setHorsLigne] = useState(false)
  const [parametres, setParametres] = useState<ParametresSimulation | null>(null)
  const [evenements, setEvenements] = useState<Evenement[]>([])
  const [a, setA] = useState<ScenarioCalcule | null>(null)
  const [b, setB] = useState<ScenarioCalcule | null>(null)
  const [enCours, setEnCours] = useState(false)
  const [duree, setDuree] = useState<number | null>(null)
  const [erreur, setErreur] = useState('')

  const charger = useCallback(async (zone: string) => {
    try {
      const d = await apiScenarios.defauts(zone)
      setDefauts(d); setParametres(d.parametres); setHorsLigne(false)
    } catch {
      setDefauts(DEFAUTS_FACTICES); setParametres(DEFAUTS_FACTICES.parametres); setHorsLigne(true)
    }
  }, [])
  useEffect(() => { void charger('Baskuy') }, [charger])

  async function lancer() {
    if (!parametres) return
    setEnCours(true); setErreur('')
    const demande = { parametres, evenements }
    const t0 = performance.now()
    const libelle = [parametres.arrondissement, ...evenements.map(e => ({ panne: 'panne', pluies: 'pluies', nouveau_quartier: 'nouveau quartier', budget: 'coupe budgétaire' })[e.type])].join(' · ')
    try {
      const resultat = horsLigne ? simulationFactice(demande) : await apiScenarios.lancer(demande)
      setA({ libelle, demande, resultat, horsLigne })
    } catch (e) {
      setErreur((e instanceof Error ? e.message : String(e)) + ' — calcul local approximatif (données fictives).')
      setA({ libelle, demande, resultat: simulationFactice(demande), horsLigne: true })
    } finally {
      setDuree((performance.now() - t0) / 1000)
      setEnCours(false)
    }
  }

  if (!defauts || !parametres) return <div className="page"><p className="empty" role="status">Chargement des paramètres…</p></div>
  return <div className="page scn-page">
    <header><h1>Comparer des scénarios</h1>
      <p>Simulation multi-acteurs (ménages, pré-collecteurs, points, camions, brigade Laabal, mairie) sur l'arrondissement choisi.
        Réglez les hypothèses, ajoutez des événements, lancez, puis figez un résultat (B) pour le comparer au scénario actif (A).</p>
      {horsLigne && <p className="notice">API de simulation injoignable : jeu de données <strong>synthétique</strong> intégré, calcul local approximatif.</p>}
      {erreur && <p className="notice error" role="alert">{erreur}</p>}</header>
    <div className="scn-grille">
      <ScenarioControlPanel zones={defauts.zones} parametres={parametres} provisoires={defauts.provisoires} evenements={evenements}
        enCours={enCours} dureeDernierCalcul={duree} peutFiger={!!a} origineEntree={defauts.origine_donnees_entree}
        changerZone={z => { setA(null); void charger(z) }} changer={setParametres} changerEvenements={setEvenements}
        lancer={() => void lancer()} figer={() => setB(a)} />
      <ScenarioComparisonView a={a} b={b} points={defauts.points} tournees={defauts.tournees} />
    </div>
  </div>
}
