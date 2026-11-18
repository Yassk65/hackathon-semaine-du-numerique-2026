import type { FeatureCollection } from 'geojson'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, type BilanImport, type LigneParametre } from './api'
import { COULEURS_STATUT, Carte } from './Carte'
import './App.css'

const LIBELLES: Record<string, string> = {
  a_verifier: 'À vérifier',
  confirme: 'Confirmés',
  rejete: 'Rejetés',
  fusionne: 'Fusionnés',
  recu: 'Reçus',
}

export default function App() {
  const [enLigne, setEnLigne] = useState<boolean | null>(null)
  const [scenarios, setScenarios] = useState<string[]>([])
  const [scenario, setScenario] = useState('reference')
  const [inventaire, setInventaire] = useState<LigneParametre[]>([])
  const [arr, setArr] = useState<FeatureCollection | null>(null)
  const [sig, setSig] = useState<FeatureCollection | null>(null)
  const [bilan, setBilan] = useState<BilanImport | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  const recharger = useCallback(() => {
    api.signalements().then(setSig).catch((e) => setErreur(String(e)))
  }, [])

  useEffect(() => {
    api.sante().then(() => setEnLigne(true)).catch(() => setEnLigne(false))
    api.scenarios().then(setScenarios).catch(() => {})
    api.arrondissements().then(setArr).catch(() => {})
    recharger()
  }, [recharger])

  useEffect(() => {
    api.inventaire(scenario).then(setInventaire).catch((e) => setErreur(String(e)))
  }, [scenario])

  const compte = useMemo(() => {
    const c: Record<string, number> = {}
    for (const f of sig?.features ?? []) {
      const s = String(f.properties?.statut)
      c[s] = (c[s] ?? 0) + 1
    }
    return c
  }, [sig])

  const zonesSynthetiques = arr?.features.some((f) => f.properties?.origine === 'synthetique')
  const provisoires = inventaire.filter((l) => l.statut === 'provisoire').length

  async function importer(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0]
    if (!f) return
    setBilan(await api.importer(f))
    e.target.value = ''
    recharger()
  }

  return (
    <div className="app">
      <header>
        <h1>Assainissement de Ouaga</h1>
        <span className={`pastille ${enLigne ? 'ok' : enLigne === false ? 'ko' : ''}`}>
          API {enLigne ? 'connectée' : enLigne === false ? 'injoignable' : '…'}
        </span>
      </header>

      <aside>
        <section>
          <h2>Signalements</h2>
          <ul className="legende">
            {Object.entries(LIBELLES).map(([s, lib]) => (
              <li key={s}>
                <i style={{ background: COULEURS_STATUT[s] }} /> {lib} <b>{compte[s] ?? 0}</b>
              </li>
            ))}
            <li><i className="synth" /> contour violet = donnée synthétique</li>
          </ul>
          <label className="bouton">
            Importer un GeoJSON
            <input type="file" accept=".geojson,.json,application/geo+json" onChange={importer} hidden />
          </label>
          {bilan && (
            <p className="bilan">
              {bilan.lisible
                ? <>{bilan.source} : {bilan.total} éléments — {Object.entries(bilan.bilan ?? {}).map(([k, v]) => `${k} ${v}`).join(' · ')}</>
                : <>Fichier refusé : {bilan.message}</>}
            </p>
          )}
        </section>

        <section>
          <h2>Scénario</h2>
          <select value={scenario} onChange={(e) => setScenario(e.target.value)}>
            {scenarios.map((s) => <option key={s}>{s}</option>)}
          </select>
          <p className="note">{provisoires} / {inventaire.length} paramètres <b>provisoires</b> (à confirmer avec la mairie)</p>
          <div className="params">
            <table>
              <tbody>
                {inventaire.map((l) => (
                  <tr key={l.chemin} title={`${l.description}\nSource : ${l.source}`}>
                    <td><code>{l.chemin}</code></td>
                    <td>{typeof l.valeur === 'object' ? JSON.stringify(l.valeur).slice(0, 40) : String(l.valeur)}</td>
                    <td className="unite">{l.unite}</td>
                    <td><span className={`statut ${l.statut}`}>{l.statut}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        {zonesSynthetiques && <p className="avertissement">Limites d'arrondissements <b>synthétiques</b> (fictives) : importer les limites OSM.</p>}
        {erreur && <p className="avertissement">{erreur}</p>}
      </aside>

      <main>
        <Carte arrondissements={arr} signalements={sig} />
      </main>
    </div>
  )
}
