import { useEffect, useRef, useState } from 'react'
import { apiIA, type RapportImport } from './api'
import { usePeut } from './session'
import { Icon, lib, nombre } from './ui'

const FORMATS = '.csv,.txt,.geojson,.json,.xlsx,.xls,.zip,.shp,.gpkg'
const ENTITES: Record<string, string> = {
  signalements: 'Signalements de dépotoirs', points_regroupement: 'Points de regroupement', zones: 'Zones de collecte',
  mixte: 'Mélange (une colonne indique le type)',
}
const STATUTS: Record<string, string> = { a_verifier: 'en file Laabal', rejete: 'rejetés avec motif', recu: 'reçus' }

/** Import intelligent : n'importe quel fichier du jury → association des colonnes → intégration + rapport. */
export function ImportIntelligent({ recharger }: { recharger: () => void }) {
  const peutImporter = usePeut('importer')
  const peutVider = usePeut('planifier')
  const [rapport, setRapport] = useState<RapportImport | null>(null)
  const [appliquer, setAppliquer] = useState(true)
  const [enCours, setEnCours] = useState(false)
  const [survol, setSurvol] = useState(false)
  const [erreur, setErreur] = useState('')
  const [importes, setImportes] = useState<{ points: number; zones: number } | null>(null)
  const champ = useRef<HTMLInputElement>(null)

  async function rafraichir() {
    try {
      const d = await apiIA.donnees()
      setImportes({ points: d.features.filter(f => f.properties.couche === 'points_regroupement').length,
        zones: d.features.filter(f => f.properties.couche === 'zones').length })
    } catch { setImportes(null) }
  }
  useEffect(() => { void rafraichir() }, [])

  async function envoyer(fichier: File | undefined) {
    if (!fichier) return
    setEnCours(true)
    setErreur('')
    setRapport(null)
    try {
      const r = await apiIA.importer(fichier, appliquer)
      setRapport(r)
      if (r.applique) { recharger(); void rafraichir() }
    } catch (e) {
      setErreur(e instanceof Error ? e.message : String(e))
    } finally {
      setEnCours(false)
      if (champ.current) champ.current.value = ''
    }
  }

  async function vider() {
    if (!window.confirm('Retirer les points de regroupement et zones importés ? Les signalements importés restent (ils ont suivi le circuit de vérification).')) return
    await apiIA.vider()
    void rafraichir()
  }

  return <div className="page import-ia">
    <header><h1>Import intelligent</h1>
      <p>Déposez n’importe quel jeu de données (CSV, Excel, GeoJSON, JSON, Shapefile zippé) : les colonnes sont reconnues,
        les coordonnées normalisées ou géocodées, et les signalements passent par le même circuit de vérification que la PWA.</p></header>

    {!peutImporter && <p className="notice">Import réservé aux rôles Brigade Laabal, Mairie et Administration.</p>}
    <section className={'panel depot' + (survol ? ' survol' : '')} aria-busy={enCours}
      onDragOver={e => { e.preventDefault(); setSurvol(true) }} onDragLeave={() => setSurvol(false)}
      onDrop={e => { e.preventDefault(); setSurvol(false); if (peutImporter) void envoyer(e.dataTransfer.files[0]) }}>
      <Icon name="upload" />
      <b>{enCours ? 'Analyse et intégration…' : 'Glissez un fichier ici'}</b>
      <input ref={champ} type="file" accept={FORMATS} disabled={!peutImporter || enCours} aria-label="Choisir un fichier à importer"
        onChange={e => void envoyer(e.target.files?.[0])} />
      <label className="case"><input type="checkbox" checked={appliquer} onChange={e => setAppliquer(e.target.checked)} />
        Intégrer directement (décocher pour un simple aperçu)</label>
    </section>
    {erreur && <p className="notice error" role="alert">{erreur}</p>}

    {rapport && <>
      <section className={'panel padded resume-import ' + (rapport.lisible ? '' : 'error')} role="status">
        <p><b>{rapport.resume}</b></p>
        <p className="note">{rapport.fichier} · {rapport.format || 'format inconnu'} · {nombre(rapport.lignes)} ligne(s) ·
          {' '}{ENTITES[rapport.entite] ?? rapport.entite} · association par {rapport.methode === 'claude' ? 'Claude' : 'règles locales (hors ligne)'}
          {' '}· {rapport.duree_s} s</p>
        {rapport.remarque_ia && <p className="note">{rapport.remarque_ia}</p>}
      </section>

      {rapport.lisible && <section className="chiffres">
        <article className="panel"><small>Signalements</small><b>{nombre(rapport.comptes.signalements)}</b>
          <small>{Object.entries(rapport.bilan_signalements).map(([k, v]) => `${v} ${STATUTS[k] ?? lib(k)}`).join(' · ') || '—'}</small></article>
        <article className="panel"><small>Points de regroupement</small><b>{nombre(rapport.comptes.points_regroupement)}</b><small>pris en compte au prochain calcul du plan</small></article>
        <article className="panel"><small>Zones de collecte</small><b>{nombre(rapport.comptes.zones)}</b><small>enregistrées</small></article>
        <article className="panel"><small>Positions géocodées</small><b>{nombre(rapport.geocodes)}</b><small>approximatives, à vérifier</small></article>
        <article className="panel"><small>Lignes écartées</small><b>{nombre(rapport.ignores)}</b><small>détail ci-dessous</small></article>
      </section>}

      <section className="grille-import">
        {rapport.association.length > 0 && <article className="panel padded">
          <h2>Colonnes reconnues</h2>
          <table><thead><tr><th>Champ du simulateur</th><th>Colonne du fichier</th><th>Méthode</th><th>Confiance</th></tr></thead>
            <tbody>{rapport.association.map(a => <tr key={a.champ}><td>{a.description}</td><td><code>{a.colonne}</code></td>
              <td>{a.methode}</td><td>{Math.round(a.confiance * 100)} %</td></tr>)}</tbody></table>
        </article>}
        <article className="panel padded">
          <h2>Anomalies et nettoyage</h2>
          {Object.keys(rapport.anomalies_par_type).length ? <p className="note">{Object.entries(rapport.anomalies_par_type)
            .map(([k, v]) => `${v} × ${k}`).join(' · ')}</p> : <p className="note">Aucune anomalie.</p>}
          {rapport.avertissements.map((a, i) => <p key={i} className="notice">{a}</p>)}
          {rapport.anomalies.length > 0 && <table><thead><tr><th>Ligne</th><th>Type</th><th>Détail</th></tr></thead>
            <tbody>{rapport.anomalies.map((a, i) => <tr key={i}><td>{a.ligne ?? '—'}</td><td>{a.type}</td><td>{a.message}</td></tr>)}</tbody></table>}
        </article>
      </section>
    </>}

    <section className="panel padded">
      <h2>Données importées conservées</h2>
      <p className="note">{importes ? `${importes.points} point(s) de regroupement et ${importes.zones} zone(s) de collecte importés.` : '…'}
        {' '}Les points importés sont gardés comme points existants au prochain « Recalculer » ; les signalements sont dans la file Laabal.</p>
      {peutVider && importes && (importes.points + importes.zones > 0) && <button onClick={() => void vider()}>Retirer les points et zones importés</button>}
    </section>
  </div>
}
