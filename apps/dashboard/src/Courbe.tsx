import { useId, useMemo, useRef, useState } from 'react'

export interface SerieCourbe {
  nom: string
  couleur: string
  moyenne: number[]
  p10: number[]
  p90: number[]
}

interface Props {
  titre: string
  sousTitre?: string
  series: SerieCourbe[]
  format: (v: number) => string
  tableau?: boolean
  intervention?: number
}

const L = 560, H = 210, G = 52, D = 16, HAUT = 12, BAS = 26

/** Courbe temporelle (moyenne + bande P10–P90) — petits multiples de la page Simulation.
 *  Une seule échelle Y, ligne de 2 px, grille discrète, réticule + infobulle au survol et au clavier. */
export function Courbe({ titre, sousTitre, series, format, tableau, intervention }: Props) {
  const [survol, setSurvol] = useState<number | null>(null)
  const zone = useRef<SVGSVGElement>(null)
  const idTitre = useId()
  const n = Math.max(0, ...series.map(s => s.moyenne.length))

  const { x, y, ticks } = useMemo(() => {
    const max = Math.max(1e-9, ...series.flatMap(s => s.p90))
    const brut = max / 4
    const puissance = 10 ** Math.floor(Math.log10(brut))
    const pas = [1, 2, 2.5, 5, 10].map(k => k * puissance).find(v => v >= brut) ?? brut
    const haut = pas * 4
    return {
      x: (i: number) => G + (n <= 1 ? 0 : (i / (n - 1)) * (L - G - D)),
      y: (v: number) => HAUT + (1 - v / haut) * (H - HAUT - BAS),
      ticks: [0, 1, 2, 3, 4].map(k => k * pas),
    }
  }, [series, n])

  const chemin = (v: number[]) => v.map((val, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(val).toFixed(1)}`).join('')
  const bande = (bas: number[], haut: number[]) =>
    chemin(haut) + bas.map((_, k) => { const i = bas.length - 1 - k; return `L${x(i).toFixed(1)},${y(bas[i]).toFixed(1)}` }).join('') + 'Z'

  function placer(clientX: number) {
    const r = zone.current?.getBoundingClientRect()
    if (!r || n === 0) return
    const px = ((clientX - r.left) / r.width) * L
    setSurvol(Math.min(n - 1, Math.max(0, Math.round(((px - G) / (L - G - D)) * (n - 1)))))
  }
  function clavier(e: React.KeyboardEvent) {
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      e.preventDefault()
      setSurvol(s => Math.min(n - 1, Math.max(0, (s ?? (e.key === 'ArrowRight' ? -1 : n)) + (e.key === 'ArrowRight' ? 1 : -1))))
    } else if (e.key === 'Escape') setSurvol(null)
  }

  const joursTicks = n > 1 ? [0, Math.round((n - 1) / 3), Math.round((2 * (n - 1)) / 3), n - 1] : [0]
  const lignesTableau = n > 0 ? [...new Set([...Array.from({ length: Math.ceil(n / 10) }, (_, k) => k * 10), n - 1])] : []
  const gauchePct = survol === null ? 0 : (x(survol) / L) * 100

  return <figure className="courbe" aria-labelledby={idTitre}>
    <figcaption id={idTitre}><strong>{titre}</strong>{sousTitre && <small>{sousTitre}</small>}</figcaption>
    {series.length > 1 && <div className="courbe-legende">{series.map(s =>
      <span key={s.nom}><i style={{ background: s.couleur }} />{s.nom}</span>)}</div>}
    <div className="courbe-zone">
      <svg ref={zone} viewBox={`0 0 ${L} ${H}`} role="img" tabIndex={0}
        aria-label={`${titre} : ${series.map(s => `${s.nom}, de ${format(s.moyenne[0] ?? 0)} à ${format(s.moyenne[n - 1] ?? 0)}`).join(' ; ')}. Flèches gauche et droite pour lire les valeurs.`}
        onPointerMove={e => placer(e.clientX)} onPointerLeave={() => setSurvol(null)} onKeyDown={clavier} onBlur={() => setSurvol(null)}>
        {ticks.map(t => <g key={t}>
          <line x1={G} x2={L - D} y1={y(t)} y2={y(t)} stroke="#e5e7eb" strokeWidth="1" />
          <text x={G - 6} y={y(t) + 4} textAnchor="end" className="courbe-axe">{format(t)}</text></g>)}
        {joursTicks.map(i => <text key={i} x={x(i)} y={H - 8} textAnchor="middle" className="courbe-axe">J{i + 1}</text>)}
        {intervention !== undefined && <g><line x1={x(intervention-1)} x2={x(intervention-1)} y1={HAUT} y2={H-BAS} stroke="#374151" strokeDasharray="4 3"/>
          <text x={x(intervention-1)} y={HAUT-2} textAnchor={intervention>n/2?'end':'start'} className="courbe-axe">Intervention · J{intervention}</text></g>}
        {series.map(s => <path key={s.nom + 'b'} d={bande(s.p10, s.p90)} fill={s.couleur} fillOpacity="0.14" stroke="none" />)}
        {series.map(s => <path key={s.nom} d={chemin(s.moyenne)} fill="none" stroke={s.couleur} strokeWidth="2"
          strokeLinejoin="round" strokeLinecap="round" />)}
        {survol !== null && <g pointerEvents="none">
          <line x1={x(survol)} x2={x(survol)} y1={HAUT} y2={H - BAS} stroke="#6b7280" strokeWidth="1" strokeDasharray="3 3" />
          {series.map(s => <circle key={s.nom} cx={x(survol)} cy={y(s.moyenne[survol] ?? 0)} r="4.5" fill={s.couleur}
            stroke="#ffffff" strokeWidth="2" />)}
        </g>}
      </svg>
      {survol !== null && <div className="courbe-infobulle" role="status" style={{ left: `${gauchePct}%` }}
        data-cote={gauchePct > 60 ? 'gauche' : 'droite'}>
        <span className="courbe-jour">Jour {survol + 1}</span>
        {series.map(s => <span key={s.nom} className="courbe-ligne"><i style={{ background: s.couleur }} />
          <b>{format(s.moyenne[survol] ?? 0)}</b><small>{series.length > 1 ? s.nom + ' · ' : ''}P10–P90 {format(s.p10[survol] ?? 0)} – {format(s.p90[survol] ?? 0)}</small></span>)}
      </div>}
    </div>
    {tableau && <div className="table-scroll courbe-tableau"><table><thead><tr><th>Jour</th>
      {series.map(s => <th key={s.nom}>{series.length > 1 ? s.nom : 'Moyenne'} (P10–P90)</th>)}</tr></thead><tbody>
      {lignesTableau.map(i => <tr key={i}><td>J{i + 1}</td>{series.map(s => <td key={s.nom}>{format(s.moyenne[i] ?? 0)}
        <small> ({format(s.p10[i] ?? 0)} – {format(s.p90[i] ?? 0)})</small></td>)}</tr>)}
    </tbody></table></div>}
  </figure>
}
