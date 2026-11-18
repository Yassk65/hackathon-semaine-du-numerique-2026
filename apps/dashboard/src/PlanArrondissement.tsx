import type { Feature, Geometry, Position } from 'geojson'
import { useMemo } from 'react'
import type { Plan, TourneePlan } from './api'
import { COULEURS_CAMIONS } from './Carte'
import { Badge, date, lib, nombre } from './ui'

interface Props {
  plan: Plan | null
  zone: Feature | null
  nom: string | null
}

interface Passage { camion: string; jour: number; heure: string; charge_t: number; couleur: string }

const heure = (min: number) => {
  const total = Math.round(6 * 60 + min) // prise de service à 6 h 00 (hypothèse d'affichage)
  return `${String(Math.floor(total / 60)).padStart(2, '0')} h ${String(total % 60).padStart(2, '0')}`
}

function anneaux(g: Geometry | undefined): Position[][] {
  if (!g) return []
  if (g.type === 'Polygon') return g.coordinates
  if (g.type === 'MultiPolygon') return g.coordinates.flat()
  return []
}

/** Plan de collecte imprimable d'un arrondissement : carte schématique, points, passages, tournées. */
export function PlanArrondissement({ plan, zone, nom }: Props) {
  const donnees = useMemo(() => {
    if (!plan || !nom) return null
    const points = plan.points.filter(p => p.zone === nom)
    const ids = new Set(points.map(p => p.id))
    const passages = new Map<string, Passage[]>()
    const tournees: { t: TourneePlan; jour: number; couleur: string; arrets: number; charge: number; debut: number; fin: number }[] = []
    for (const j of plan.jours) {
      j.tournees.forEach((t, i) => {
        const couleur = COULEURS_CAMIONS[i % COULEURS_CAMIONS.length]
        const dansZone = t.arrets.filter(a => a.type === 'point' && ids.has(a.nom))
        if (!dansZone.length) return
        for (const a of dansZone) {
          const l = passages.get(a.nom) ?? []
          l.push({ camion: t.camion, jour: j.jour, heure: heure(a.arrivee_min), charge_t: a.charge_t ?? 0, couleur })
          passages.set(a.nom, l)
        }
        tournees.push({ t, jour: j.jour, couleur, arrets: dansZone.length,
          charge: dansZone.reduce((s, a) => s + (a.charge_t ?? 0), 0),
          debut: Math.min(...dansZone.map(a => a.arrivee_min)), fin: Math.max(...dansZone.map(a => a.arrivee_min)) })
      })
    }
    const nonServis = plan.non_servis.filter(n => n.zone === nom || (n.id !== undefined && ids.has(n.id)))
    return { points, passages, tournees, nonServis }
  }, [plan, nom])

  if (!plan) return <section className="panel padded"><h2>Plan de collecte</h2>
    <p>Aucun plan calculé. Lancez un recalcul depuis la carte opérationnelle.</p></section>
  if (!nom || !donnees) return <section className="panel padded no-print"><h2>Plan de collecte de l’arrondissement</h2>
    <p>Choisissez un arrondissement pour obtenir son plan imprimable (points, passages des camions, tournées).</p></section>

  const { points, passages, tournees, nonServis } = donnees
  const f = plan.jours.length
  const vol = points.reduce((s, p) => s + p.volume_m3_j, 0)
  const pop = points.reduce((s, p) => s + p.population, 0)
  const tonnes = points.reduce((s, p) => s + p.charge_t, 0)
  const volNs = nonServis.reduce((s, n) => s + (n.volume_m3_j ?? 0), 0)

  // ---------------------------------------------------------------- carte schématique (SVG)
  const contour = anneaux(zone?.geometry)
  const xs = [...contour.flat().map(c => c[0]), ...points.map(p => p.lon)]
  const ys = [...contour.flat().map(c => c[1]), ...points.map(p => p.lat)]
  const [x0, x1, y0, y1] = xs.length ? [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)] : [0, 1, 0, 1]
  const kx = Math.cos(((y0 + y1) / 2) * Math.PI / 180)
  const L = 640, marge = 16
  const echelle = (L - 2 * marge) / Math.max((x1 - x0) * kx, y1 - y0, 1e-9)
  const H = Math.round((y1 - y0) * echelle + 2 * marge)
  const px = (lon: number) => marge + (lon - x0) * kx * echelle
  const py = (lat: number) => marge + (y1 - lat) * echelle
  const chemin = (coords: Position[]) => coords.map((c, i) => `${i ? 'L' : 'M'}${px(c[0]).toFixed(1)},${py(c[1]).toFixed(1)}`).join('')
  const idClip = 'clip-' + nom.replace(/\W/g, '')
  const numero = new Map(points.map((p, i) => [p.id, i + 1]))

  return <section className="panel padded plan-arr">
    <header className="between">
      <div><h2>Plan de collecte · {nom}</h2>
        <p className="note">Scénario « {lib(plan.scenario)} » · plan n°{plan.id} du {date(plan.calcule_le)} · cycle de vidage de {f} jour(s)</p></div>
      <span className="badge provisoire">Paramètres provisoires · à confirmer avec la mairie</span>
    </header>

    <div className="plan-kpis plan-kpis-5">
      <div><b>{points.length}</b><span>points de regroupement</span></div>
      <div><b>{nombre(pop)}</b><span>habitants rattachés <Badge value="estimee" /></span></div>
      <div><b>{nombre(Math.round(vol * 10) / 10)} m³</b><span>pré-collectés / jour</span></div>
      <div><b>{nombre(Math.round(tonnes * 10) / 10)} t</b><span>à enlever par cycle</span></div>
      <div className={volNs > 0 ? 'alerte' : ''}><b>{nombre(Math.round(volNs * 10) / 10)} m³</b><span>/ jour non servis</span></div>
    </div>

    <figure className="schema">
      <svg viewBox={`0 0 ${L} ${H}`} role="img" aria-label={`Carte schématique de ${nom} : ${points.length} points et ${tournees.length} tournées`}>
        <defs><clipPath id={idClip}>{contour.map((a, i) => <path key={i} d={chemin(a) + 'Z'} />)}</clipPath></defs>
        {contour.map((a, i) => <path key={i} d={chemin(a) + 'Z'} fill="#f3f6f4" stroke="#526358" strokeDasharray="5 4" />)}
        <g clipPath={contour.length ? `url(#${idClip})` : undefined}>
          {tournees.map(({ t, jour, couleur }) => <path key={t.camion + jour} d={chemin(t.geometrie)} fill="none" stroke={couleur}
            strokeWidth="2" strokeOpacity=".75" strokeDasharray={jour ? '6 3' : undefined} />)}
        </g>
        {points.map(p => <g key={p.id} transform={`translate(${px(p.lon).toFixed(1)},${py(p.lat).toFixed(1)})`}>
          <circle r="9" fill="#14532d" stroke={p.nouveau ? '#f59e0b' : '#fff'} strokeWidth="2" />
          <text textAnchor="middle" dy="3.5" fontSize="9" fill="#fff" fontWeight="700">{numero.get(p.id)}</text></g>)}
        {nonServis.filter(n => n.lon !== undefined).map((n, i) => <circle key={i} cx={px(n.lon as number)} cy={py(n.lat as number)}
          r="7" fill="none" stroke="#b91c1c" strokeWidth="2" />)}
      </svg>
      <figcaption>Cercles verts numérotés : points de regroupement (contour orange = nouveau). Traits colorés : tournées
        (plein = jour 1, tirets = jour 2). Cercles rouges : besoins non servis. Schéma sans échelle cartographique ;
        données © contributeurs OpenStreetMap (ODbL).</figcaption>
    </figure>

    <h3>Points de regroupement et passages des camions</h3>
    <div className="table-scroll"><table><thead><tr><th>N°</th><th>Point</th><th>Volume</th><th>Remplissage au vidage</th>
      <th>Jour</th><th>Passages (camion · heure · charge)</th></tr></thead><tbody>
      {points.map(p => <tr key={p.id}><td>{numero.get(p.id)}</td><td>{p.id}{p.nouveau && <> <span className="badge provisoire">nouveau</span></>}</td>
        <td>{nombre(p.volume_m3_j)} m³/j</td><td>{Math.round(p.remplissage * 100)} %</td><td>Jour {p.jour + 1}</td>
        <td>{(passages.get(p.id) ?? []).map((x, i) => <span key={i} className="passage"><i style={{ background: x.couleur }} />
          {x.camion} · {x.heure} · {nombre(x.charge_t)} t</span>)}
          {!passages.get(p.id)?.length && <span className="reason">Aucun passage planifié</span>}</td></tr>)}
    </tbody></table></div>

    <h3>Tournées qui desservent l’arrondissement</h3>
    <div className="table-scroll"><table><thead><tr><th>Jour</th><th>Camion</th><th>Arrêts ici</th><th>Passage dans la zone</th>
      <th>Collecté ici</th><th>Tournée complète</th></tr></thead><tbody>
      {tournees.sort((a, b) => a.jour - b.jour || a.debut - b.debut).map(({ t, jour, couleur, arrets, charge, debut, fin }) =>
        <tr key={t.camion + jour}><td>Jour {jour + 1}</td><td><span className="passage"><i style={{ background: couleur }} />{t.camion}</span></td>
          <td>{arrets}</td><td>{heure(debut)} → {heure(fin)}</td><td>{nombre(Math.round(charge * 10) / 10)} t</td>
          <td>{nombre(t.km)} km · {t.voyages} voyage(s) · {nombre(t.duree_h)} h · {nombre(t.cout_fcfa)} FCFA</td></tr>)}
    </tbody></table></div>

    <h3>Secteurs à surveiller</h3>
    {nonServis.length ? <ul className="controles">{nonServis.map((n, i) => <li key={i} className="ko"><span aria-hidden="true">!</span>
      <div><strong>{n.raison}</strong><small>{[n.mailles ? n.mailles + ' maille(s)' : '', n.population ? nombre(n.population) + ' habitants' : '',
        n.volume_m3_j ? nombre(n.volume_m3_j) + ' m³/j' : '', n.charge_non_collectee_t ? nombre(n.charge_non_collectee_t) + ' t non collectées' : '',
        n.id ? 'point ' + n.id : ''].filter(Boolean).join(' · ')}</small></div></li>)}</ul>
      : <p className="note">Tous les besoins estimés de l’arrondissement sont servis par ce plan.</p>}
    <p className="note">Heures indicatives, prise de service supposée à 6 h 00. Demande estimée
      ({plan.demande.methode === 'proxy_voirie' ? 'voirie résidentielle OSM' : 'bâti Google Open Buildings'}) calée sur une population provisoire.</p>
  </section>
}
