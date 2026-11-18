import { useMemo, useState } from 'react'
import { apiIA, type EvenementSimulation, type Plan, type ReponseConsole } from './api'
import { nombre } from './ui'

/** Événements datés injectés pendant la simulation (spécification §3) : pluies, panne, nouveau quartier, pic. */

const LIBELLES: Record<EvenementSimulation['type'], string> = {
  pluies: 'Saison des pluies',
  panne: 'Panne de camions',
  nouveau_quartier: 'Nouveau quartier',
  pic_signalements: 'Pic de signalements',
  depotoir: 'Dépotoir signalé',
}

export function decrire(e: EvenementSimulation): string {
  switch (e.type) {
    case 'pluies': return `Pluies${e.secteur ? ` sur ${e.secteur}` : ''} du jour ${e.jour} au jour ${e.fin}`
      + (e.facteur_vitesse ? ` (camions à ${Math.round(e.facteur_vitesse * 100)} %)` : '')
    case 'panne': return `Jour ${e.jour} : ${e.camions_ids?.length ? e.camions_ids.join(', ') : `${e.camions} camion(s)`} en panne pendant ${e.duree_jours} jours`
    case 'depotoir': return `Jour ${e.jour} : dépotoir de ${nombre(e.volume_m3 ?? 0)} m³ signalé${e.nom ? ` (${e.nom})` : ''}`
    case 'nouveau_quartier': return `Jour ${e.jour} : ${e.nom ?? 'nouveau quartier'} (${nombre(e.population ?? 0)} hab.)`
    case 'pic_signalements': return `Signalements × ${e.facteur} du jour ${e.jour} au jour ${e.fin}`
  }
}

/** Carré d'environ 1 km, poussé vers la périphérie de la zone choisie (là où la ville s'étend). */
function polygonePeripherie(plan: Plan, zone: string): [number, number][] {
  const tous = plan.points
  const pts = tous.filter(p => p.zone === zone)
  const moy = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / Math.max(xs.length, 1)
  const cx = moy(tous.map(p => p.lon)), cy = moy(tous.map(p => p.lat))
  const zx = moy((pts.length ? pts : tous).map(p => p.lon)), zy = moy((pts.length ? pts : tous).map(p => p.lat))
  const dx = zx - cx, dy = zy - cy
  const n = Math.hypot(dx, dy) || 1
  const ox = zx + (dx / n) * 0.014, oy = zy + (dy / n) * 0.014  // ≈ 1,5 km vers l'extérieur
  const r = 0.0045
  return [[ox - r, oy - r], [ox + r, oy - r], [ox + r, oy + r], [ox - r, oy + r]]
}

interface Props {
  plan: Plan
  jours: number
  evenements: EvenementSimulation[]
  onChange: (e: EvenementSimulation[]) => void
}

export function EvenementsSimulation({ plan, jours, evenements, onChange }: Props) {
  const zones = useMemo(() => [...new Set(plan.points.map(p => p.zone).filter(Boolean))].sort() as string[], [plan])
  const [type, setType] = useState<EvenementSimulation['type']>('panne')
  const [jour, setJour] = useState(10)
  const [fin, setFin] = useState(30)
  const [camions, setCamions] = useState(5)
  const [duree, setDuree] = useState(7)
  const [population, setPopulation] = useState(30000)
  const [zone, setZone] = useState('')
  const [facteur, setFacteur] = useState(3)

  const fin_ = Math.max(fin, jour)
  const valide = jour >= 1 && jour <= jours && fin_ <= jours

  function ajouter() {
    if (!valide) return
    let e: EvenementSimulation
    if (type === 'pluies') e = { type, jour, fin: fin_ }
    else if (type === 'pic_signalements') e = { type, jour, fin: fin_, facteur }
    else if (type === 'panne') e = { type, jour, camions, duree_jours: duree }
    else {
      const z = zone || zones[0] || ''
      e = { type, jour, population, nom: `Nouveau quartier (${z || 'périphérie'})`, polygone: polygonePeripherie(plan, z),
        equipement_routier: 0.5 }
    }
    onChange([...evenements, e].sort((a, b) => a.jour - b.jour))
  }

  const champ = (libelle: string, valeur: number, set: (v: number) => void, min = 1, max = jours) =>
    <label>{libelle}<input type="number" min={min} max={max} value={valeur} onChange={e => set(Number(e.target.value))} /></label>

  return <section className="panel padded sim-evenements" aria-labelledby="titre-evenements">
    <h2 id="titre-evenements">Événements datés</h2>
    <ConsoleIA plan={plan} jours={jours} injecter={e => onChange([...evenements, ...e].sort((a, b) => a.jour - b.jour))} />
    <p className="note">Injectés pendant la simulation, à graine égale : comparez avec et sans en épinglant une simulation.</p>
    {evenements.length > 0 ? <ul>
      {evenements.map((e, i) => <li key={i}><span>{decrire(e)}</span>
        <button className="text-button" onClick={() => onChange(evenements.filter((_, k) => k !== i))}>Retirer</button></li>)}
    </ul> : <p className="note">Aucun événement : le scénario se déroule sans imprévu daté.</p>}
    <div className="sim-evenements-ajout">
      <label>Type<select value={type} onChange={e => setType(e.target.value as EvenementSimulation['type'])}>
        {Object.entries(LIBELLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      {champ(type === 'pluies' || type === 'pic_signalements' ? 'Du jour' : 'Jour', jour, setJour)}
      {(type === 'pluies' || type === 'pic_signalements') && champ('au jour', fin_, setFin, jour)}
      {type === 'pic_signalements' && champ('× signalements', facteur, setFacteur, 1, 20)}
      {type === 'panne' && <>{champ('Camions', camions, setCamions, 1, 50)}{champ('Durée (jours)', duree, setDuree, 1, 60)}</>}
      {type === 'nouveau_quartier' && <>
        {champ('Habitants', population, setPopulation, 500, 500000)}
        <label>Près de<select value={zone || zones[0] || ''} onChange={e => setZone(e.target.value)}>
          {zones.map(z => <option key={z} value={z}>{z}</option>)}</select></label>
      </>}
      <button onClick={ajouter} disabled={!valide}>Ajouter</button>
    </div>
    {!valide && <p className="notice error" role="alert">Dates entre 1 et {jours} (horizon simulé).</p>}
  </section>
}

/** Console IA : un incident décrit en français → aperçu des perturbations détectées → injection confirmée. */
function ConsoleIA({ plan, jours, injecter }: { plan: Plan; jours: number; injecter: (e: EvenementSimulation[]) => void }) {
  const [texte, setTexte] = useState('')
  const [jour, setJour] = useState(1)
  const [enCours, setEnCours] = useState(false)
  const [apercu, setApercu] = useState<ReponseConsole | null>(null)
  const [erreur, setErreur] = useState('')

  async function interpreter() {
    if (!texte.trim()) return
    setEnCours(true)
    setErreur('')
    try {
      setApercu(await apiIA.console({ texte, plan_id: plan.id, jour, jours }))
    } catch (e) {
      setErreur(e instanceof Error ? e.message : String(e))
    } finally {
      setEnCours(false)
    }
  }

  return <div className="console-ia">
    <label htmlFor="console-ia-texte"><b>Console IA</b> · décrivez un incident, une météo ou une consigne</label>
    <textarea id="console-ia-texte" rows={2} value={texte} placeholder="Ex. : Il pleut très fort sur Tampouy, le camion #3 est en panne et 50 m³ de déchets sont signalés près du marché de Cissin"
      onChange={e => setTexte(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) void interpreter() }} />
    <div className="console-ia-actions">
      <label>À partir du jour<input type="number" min={1} max={jours} value={jour} onChange={e => setJour(Number(e.target.value))} /></label>
      <button className="primary" disabled={enCours || !texte.trim()} onClick={() => void interpreter()}>{enCours ? 'Analyse…' : 'Interpréter'}</button>
    </div>
    {erreur && <p className="notice error" role="alert">{erreur}</p>}
    {apercu && <div className="console-ia-apercu" role="status">
      <p><b>{apercu.resume}</b> <span className={'badge ' + (apercu.source === 'claude' ? 'ia' : '')}>
        {apercu.source === 'claude' ? 'Claude' : 'Règles locales (hors ligne)'}</span> <small>{apercu.duree_s} s</small></p>
      {apercu.remarque && <p className="note">{apercu.remarque}</p>}
      {apercu.lignes.length > 0 && <ol>{apercu.lignes.map((l, i) => <li key={i}>{l}</li>)}</ol>}
      {apercu.avertissements.length > 0 && <ul className="avertissements">{apercu.avertissements.map((a, i) => <li key={i}>⚠ {a}</li>)}</ul>}
      <details><summary>Actions structurées (JSON)</summary><pre>{JSON.stringify(apercu.actions, null, 2)}</pre></details>
      <div className="console-ia-actions">
        <button className="primary" disabled={!apercu.evenements.length} onClick={() => { injecter(apercu.evenements); setApercu(null); setTexte('') }}>
          Injecter dans la simulation ({apercu.evenements.length})</button>
        <button onClick={() => setApercu(null)}>Annuler</button>
      </div>
    </div>}
  </div>
}
