import { useEffect, useRef, useState } from 'react'
import type { Map as CarteML } from 'maplibre-gl'
import type { Plan, TourneePlan } from './api'
import { LectureFlotte, LectureTournee } from './LectureTournee'

const TOUS = '__tous__'
import { Icon, lib } from './ui'

interface Props {
  plan: Plan; jour?: Plan['jours'][number]; tournees: TourneePlan[]; tournee?: TourneePlan; carte: CarteML | null
  reduit: boolean; setReduit: (v: boolean) => void; choisirJour: (j: number) => void; choisirCamion: (id: string) => void
  afficherTrajets: () => void; trajetsVisibles: boolean; edition: boolean
}

export function PanneauTournees({ plan, jour, tournees, tournee, carte, reduit, setReduit, choisirJour,
  choisirCamion, afficherTrajets, trajetsVisibles, edition }: Props) {
  const [hauteur, setHauteur] = useState(156)
  // Par défaut, toute la flotte du jour roule en même temps ; on peut suivre un camion en particulier.
  const [flotte, setFlotte] = useState(true)
  const panneau = useRef<HTMLElement>(null)
  const prise = useRef<{ y: number; hauteur: number } | null>(null)
  const [maximum, setMaximum] = useState(() => Math.max(112, Math.round(window.innerHeight * 0.55)))
  useEffect(() => {
    const parent = panneau.current?.parentElement
    if (!parent) return
    const observer = new ResizeObserver(() => setMaximum(Math.max(112, Math.floor(parent.clientHeight * 0.55))))
    observer.observe(parent)
    return () => observer.disconnect()
  }, [])
  function ajuster(px: number) {
    setHauteur(Math.max(112, Math.min(maximum, px)))
  }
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
          {plan.jours.map(j => <option key={j.jour} value={j.jour}>Jour {j.jour + 1} · {j.tournees.length} camions</option>)}</select>
        {tournee && <select aria-label="Camion à suivre" value={flotte ? TOUS : tournee.camion}
          onChange={e => { const v = e.target.value; setFlotte(v === TOUS); if (v !== TOUS) choisirCamion(v) }}>
          <option value={TOUS}>Tous les camions ({tournees.length})</option>
          {tournees.map(t => <option key={t.camion} value={t.camion}>{lib(t.camion)}</option>)}</select>}
      </div>
      {!tournee ? <p>Aucun trajet disponible pour ce jour.</p> : !trajetsVisibles ? <button onClick={afficherTrajets}>
        Afficher les tournées</button> : edition ? <p>Lecture suspendue pendant la saisie sur la carte.</p> :
        carte && (flotte ? <LectureFlotte key={plan.id + '/' + jour?.jour} carte={carte} tournees={tournees} />
          : <LectureTournee key={plan.id + '/' + jour?.jour + '/' + tournee.camion} carte={carte} tournee={tournee}
          agrandir={() => ajuster(350)} />)}
    </div>
  </section>
}
