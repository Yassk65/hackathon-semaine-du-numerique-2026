import { useEffect, useMemo, useRef, useState } from 'react'
import type { Map as CarteML } from 'maplibre-gl'
import type { Plan, TourneePlan } from './api'
import { couleurCamion } from './Carte'
import { HorairesTournee, LectureFlotte, LectureTournee } from './LectureTournee'
import { Icon, lib, nombre } from './ui'

const TOUS = '__tous__'
const collecte = (t: TourneePlan) => t.arrets.filter(a => a.type === 'point' || a.type === 'depotoir')

interface Props {
  plan: Plan; jour?: Plan['jours'][number]; tournees: TourneePlan[]; tournee?: TourneePlan; carte: CarteML | null
  reduit: boolean; setReduit: (v: boolean) => void; choisirJour: (j: number) => void; choisirCamion: (id: string) => void
  afficherTrajets: () => void; trajetsVisibles: boolean; edition: boolean
}

/** Panneau inférieur : jour → tournée (ou toute la flotte), horaires, et répertoire de toutes les tournées. */
export function PanneauTournees({ plan, jour, tournees, tournee, carte, reduit, setReduit, choisirJour,
  choisirCamion, afficherTrajets, trajetsVisibles, edition }: Props) {
  const [hauteur, setHauteur] = useState(220)
  // Par défaut, toute la flotte du jour roule en même temps ; on peut suivre un camion en particulier.
  const [flotte, setFlotte] = useState(true)
  const [repertoire, setRepertoire] = useState(false)
  const [recherche, setRecherche] = useState('')
  const panneau = useRef<HTMLElement>(null)
  const prise = useRef<{ y: number; hauteur: number } | null>(null)
  const [maximum, setMaximum] = useState(() => Math.max(112, Math.round(window.innerHeight * 0.6)))
  useEffect(() => {
    const parent = panneau.current?.parentElement
    if (!parent) return
    const observer = new ResizeObserver(() => setMaximum(Math.max(112, Math.floor(parent.clientHeight * 0.6))))
    observer.observe(parent)
    return () => observer.disconnect()
  }, [])
  function ajuster(px: number) {
    setHauteur(Math.max(112, Math.min(maximum, px)))
  }
  const resume = useMemo(() => ({
    vehicules: new Set(tournees.map(t => t.camion)).size,
    sorties: tournees.reduce((s, t) => s + t.voyages, 0),
    arrets: tournees.reduce((s, t) => s + collecte(t).length, 0),
    tonnes: tournees.reduce((s, t) => s + t.charge_t, 0),
    cout: tournees.reduce((s, t) => s + t.cout_fcfa, 0),
  }), [tournees])
  const groupes = useMemo(() => {
    const q = recherche.trim().toLowerCase()
    return plan.jours.map(j => ({ jour: j.jour, lignes: j.tournees.filter(t => t.geometrie.length >= 2 && (!q
      || t.camion.toLowerCase().includes(q) || lib(t.type).toLowerCase().includes(q)
      || t.arrets.some(a => a.nom.toLowerCase().includes(q)))).sort((a, b) => a.camion.localeCompare(b.camion)) }))
      .filter(g => g.lignes.length)
  }, [plan, recherche])
  function selectionner(j: number, camion: string) {
    choisirJour(j); choisirCamion(camion); setFlotte(false); setRepertoire(false)
  }
  const carteDispo = !!carte && trajetsVisibles && !edition

  return <section ref={panneau} className={'lecture-plan' + (reduit ? ' reduit' : '')}
    style={reduit ? undefined : { height: Math.min(hauteur, maximum) }} aria-label="Tournées planifiées">
    {!reduit && <div className="poignee-tournees" role="separator" aria-orientation="horizontal" tabIndex={0}
      aria-label="Hauteur du panneau des tournées" aria-controls="contenu-tournees" aria-valuenow={Math.min(hauteur, maximum)}
      aria-valuemin={112} aria-valuemax={maximum}
      onPointerDown={e => { e.currentTarget.setPointerCapture(e.pointerId)
        prise.current = { y: e.clientY, hauteur: panneau.current?.clientHeight ?? hauteur } }}
      onPointerMove={e => { if (prise.current) ajuster(prise.current.hauteur + prise.current.y - e.clientY) }}
      onLostPointerCapture={() => { prise.current = null }}
      onKeyDown={e => { if (['ArrowUp', 'ArrowDown', 'Home', 'End'].includes(e.key)) {
        e.preventDefault()
        ajuster(e.key === 'Home' ? 112 : e.key === 'End' ? window.innerHeight : hauteur + (e.key === 'ArrowUp' ? 24 : -24))
      } }}><i /></div>}
    <header><Icon name="camion" /><strong>Tournées planifiées</strong><small>Plan n° {plan.id} · {lib(plan.scenario)}</small>
      <button className="plier-tournees" aria-expanded={!reduit} aria-controls="contenu-tournees"
        onClick={() => setReduit(!reduit)}>{reduit ? 'Ouvrir' : 'Réduire'}</button></header>
    <div id="contenu-tournees" hidden={reduit}>
      <div className="choix-tournee">
        <select aria-label="Jour de la tournée" value={jour?.jour ?? 0} onChange={e => choisirJour(Number(e.target.value))}>
          {plan.jours.map(j => <option key={j.jour} value={j.jour}>Jour {j.jour + 1} · {new Set(j.tournees.map(t => t.camion)).size} camions</option>)}</select>
        {tournee && <select aria-label="Tournée à suivre" value={flotte ? TOUS : tournee.camion}
          onChange={e => { const v = e.target.value; setFlotte(v === TOUS); if (v !== TOUS) choisirCamion(v) }}>
          <option value={TOUS}>Toute la flotte du jour</option>
          {tournees.map(t => <option key={t.camion} value={t.camion}>{lib(t.camion)} · {collecte(t).length} arrêts</option>)}</select>}
        <button aria-expanded={repertoire} onClick={() => { setRepertoire(!repertoire); if (!repertoire) ajuster(420) }}>
          {repertoire ? 'Fermer la liste' : 'Toutes les tournées'}</button>
      </div>
      <dl className="resume-tournees" aria-label={`Jour ${(jour?.jour ?? 0) + 1}`}>
        <div><dt>Véhicules uniques</dt><dd>{resume.vehicules}</dd></div>
        <div><dt>Sorties (voyages au CTVD)</dt><dd>{resume.sorties}</dd></div>
        <div><dt>Arrêts de collecte</dt><dd>{resume.arrets}</dd></div>
        <div><dt>Charge</dt><dd>{nombre(Math.round(resume.tonnes * 10) / 10)} t</dd></div>
        <div><dt>Coût des tournées</dt><dd>{nombre(resume.cout)} FCFA</dd></div>
      </dl>

      {repertoire && <div className="repertoire-tournees">
        <input type="search" aria-label="Rechercher une tournée" placeholder="Camion, type ou point desservi…" value={recherche}
          onChange={e => setRecherche(e.target.value)} />
        {!groupes.length && <p className="empty">Aucune tournée pour cette recherche.</p>}
        {groupes.map(g => <section key={g.jour}><h3>Jour {g.jour + 1} · {g.lignes.length} tournée(s)</h3>
          <table><thead><tr><th>Camion</th><th>Sorties</th><th>Arrêts</th><th>Charge</th><th>Km</th><th>Coût</th></tr></thead>
            <tbody>{g.lignes.map(t => <tr key={t.camion} className={!flotte && tournee?.camion === t.camion && jour?.jour === g.jour ? 'selected' : ''}>
              <td><button className="text-button" onClick={() => selectionner(g.jour, t.camion)}>
                <i className="puce-camion" style={{ background: couleurCamion(t.camion) }} />{lib(t.camion)}</button></td>
              <td>{t.voyages}</td><td>{collecte(t).length}</td><td className="nowrap">{nombre(t.charge_t)} t</td>
              <td>{nombre(Math.round(t.km))}</td><td className="nowrap">{nombre(t.cout_fcfa)} FCFA</td></tr>)}</tbody></table></section>)}
      </div>}

      {!repertoire && (!tournee ? <p>Aucun trajet disponible pour ce jour.</p>
        : !carteDispo ? <>
          {!carte && <p className="notice">Carte indisponible : horaires de la tournée sélectionnée ci-dessous.</p>}
          {carte && !trajetsVisibles && <button onClick={afficherTrajets}>Afficher les tournées sur la carte</button>}
          {edition && <p>Lecture suspendue pendant la saisie sur la carte.</p>}
          <h3 className="titre-horaires">{lib(tournee.camion)} · horaires</h3><HorairesTournee tournee={tournee} /></>
        : flotte ? <LectureFlotte key={plan.id + '/' + jour?.jour} carte={carte!} tournees={tournees} />
          : <LectureTournee key={plan.id + '/' + jour?.jour + '/' + tournee.camion} carte={carte!} tournee={tournee}
            agrandir={() => ajuster(380)} />)}
    </div>
  </section>
}
