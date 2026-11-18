import { useEffect, useMemo, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'
import type { FeatureCollection } from 'geojson'
import { BadgeOrigine } from './BadgeOrigine'
import type { Origine, PointZone, ResultatSimulation, ScenarioCalcule, SerieJournaliere, TourneeZone } from './types'

const fmt = (v: number, d = 0) => new Intl.NumberFormat('fr-FR', { maximumFractionDigits: d }).format(v)

interface CarteKpi { cle: string; titre: string; unite: string; mieux: 'haut' | 'bas'; decimales?: number }
const KPIS: CarteKpi[] = [
  { cle: 'produits_t_total', titre: 'Déchets produits', unite: 't', mieux: 'bas' },
  { cle: 'collectes_t_total', titre: 'Déchets collectés (CTVD)', unite: 't', mieux: 'haut' },
  { cle: 'resorbes_t_total', titre: 'Dépôts résorbés (Laabal)', unite: 't', mieux: 'haut' },
  { cle: 'cout_par_tonne_fcfa_final', titre: 'Coût par tonne collectée', unite: 'FCFA/t', mieux: 'bas' },
  { cle: 'budget_utilise_pct_final', titre: 'Budget utilisé (rythme)', unite: '%', mieux: 'bas', decimales: 1 },
  { cle: 'depotoirs_actifs_final', titre: 'Dépotoirs actifs en fin de période', unite: '', mieux: 'bas' },
  { cle: 'taux_abonnement_pct_final', titre: 'Abonnement en fin de période', unite: '%', mieux: 'haut', decimales: 1 },
  { cle: 'couverture_pct_moyen', titre: 'Couverture (pré-collecte + apport)', unite: '%', mieux: 'haut', decimales: 1 },
]
const COURBES = [
  { nom: 'collectes_t', titre: 'Collecte journalière (t)' },
  { nom: 'stock_sauvage_t', titre: 'Stock de dépôts sauvages (t)' },
  { nom: 'points_satures', titre: 'Points de regroupement saturés' },
  { nom: 'taux_abonnement_pct', titre: "Taux d'abonnement (%)" },
]

function Courbe({ titre, a, b }: { titre: string; a?: SerieJournaliere; b?: SerieJournaliere }) {
  if (!a) return null
  const L = 520, H = 170, m = 34
  const toutes = [...a.p90, ...a.p10, ...(b ? [...b.p90, ...b.p10] : [])]
  const max = Math.max(1e-9, ...toutes), min = Math.min(0, ...toutes)
  const x = (i: number, n: number) => m + (L - m - 8) * i / Math.max(n - 1, 1)
  const y = (v: number) => H - 22 - (H - 34) * (v - min) / (max - min)
  const ligne = (s: number[]) => s.map((v, i) => `${i ? 'L' : 'M'}${x(i, s.length).toFixed(1)},${y(v).toFixed(1)}`).join('')
  const bande = (s: SerieJournaliere) => ligne(s.p90) + s.p10.map((_v, i) => `L${x(s.p10.length - 1 - i, s.p10.length).toFixed(1)},${y(s.p10[s.p10.length - 1 - i]).toFixed(1)}`).join('') + 'Z'
  return <figure className="scn-courbe">
    <figcaption>{titre}</figcaption>
    <svg viewBox={`0 0 ${L} ${H}`} role="img" aria-label={titre + ' : moyenne et intervalle P10–P90'}>
      <line x1={m} x2={L - 8} y1={H - 22} y2={H - 22} stroke="#cbd5e1" />
      <text x={2} y={14} fontSize="10" fill="#64748b">{fmt(max, 1)}</text>
      <text x={2} y={H - 22} fontSize="10" fill="#64748b">{fmt(min, 1)}</text>
      <text x={m} y={H - 6} fontSize="10" fill="#64748b">J1</text>
      <text x={L - 36} y={H - 6} fontSize="10" fill="#64748b">J{a.moyenne.length}</text>
      {b && <><path d={bande(b)} fill="#94a3b8" opacity=".22" /><path d={ligne(b.moyenne)} fill="none" stroke="#475569" strokeWidth="1.6" strokeDasharray="5 3" /></>}
      <path d={bande(a)} fill="#16a34a" opacity=".2" /><path d={ligne(a.moyenne)} fill="none" stroke="#15803d" strokeWidth="2" />
    </svg>
    <small>Trait plein : A (bande P10–P90){b ? ' · pointillé : B figé' : ''}</small>
  </figure>
}

function CarteScenario({ resultat, points, tournees, filtre }: { resultat: ResultatSimulation; points: PointZone[]; tournees: TourneeZone[]; filtre: Origine | '' }) {
  const div = useRef<HTMLDivElement>(null)
  const carte = useRef<maplibregl.Map | null>(null)
  const donnees = useMemo<FeatureCollection>(() => {
    const feats = resultat.geojson.features.filter(f => !filtre || f.properties?.origine === filtre)
    const lignes = resultat.geojson.features.some(f => f.properties?.couche === 'tournees') ? [] : tournees.map(t => ({
      type: 'Feature' as const, geometry: { type: 'LineString' as const, coordinates: t.geometrie },
      properties: { couche: 'tournees', camion: t.camion, origine: 'estimee' } }))
    return { type: 'FeatureCollection', features: [...feats, ...lignes.filter(f => !filtre || f.properties.origine === filtre)] }
  }, [resultat, tournees, filtre])
  useEffect(() => {
    if (!div.current || carte.current) return
    const m = new maplibregl.Map({ container: div.current, center: points[0] ? [points[0].lon, points[0].lat] : [-1.5197, 12.3714], zoom: 12.5,
      style: { version: 8, sources: { osm: { type: 'raster', tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], tileSize: 256,
        attribution: '© contributeurs OpenStreetMap (ODbL)' } }, layers: [{ id: 'fond', type: 'background', paint: { 'background-color': '#eef2ef' } },
        { id: 'osm', type: 'raster', source: 'osm', paint: { 'raster-opacity': 0.55 } }] } })
    m.addControl(new maplibregl.NavigationControl(), 'top-right')
    m.on('load', () => {
      m.addSource('scn', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      const couleurs = ['#2563eb', '#db2777', '#ea580c', '#0891b2', '#7c3aed', '#65a30d', '#be123c', '#0f766e']
      m.addLayer({ id: 'scn-tournees', type: 'line', source: 'scn', filter: ['==', ['get', 'couche'], 'tournees'],
        paint: { 'line-width': 3, 'line-opacity': 0.8, 'line-color': ['match', ['%', ['to-number', ['slice', ['get', 'camion'], -2], 0], 8],
          0, couleurs[0], 1, couleurs[1], 2, couleurs[2], 3, couleurs[3], 4, couleurs[4], 5, couleurs[5], 6, couleurs[6], couleurs[7]] } })
      m.addLayer({ id: 'scn-zones', type: 'circle', source: 'scn', filter: ['==', ['get', 'couche'], 'zones_affectees'],
        paint: { 'circle-radius': 22, 'circle-color': '#0284c7', 'circle-opacity': 0.18, 'circle-stroke-color': '#0284c7', 'circle-stroke-width': 1 } })
      m.addLayer({ id: 'scn-points', type: 'circle', source: 'scn', filter: ['==', ['get', 'couche'], 'points_regroupement'],
        paint: { 'circle-radius': 7, 'circle-stroke-color': '#fff', 'circle-stroke-width': 2,
          'circle-color': ['case', ['!', ['get', 'accessible']], '#0284c7', ['get', 'sature'], '#dc2626', ['>', ['get', 'remplissage'], 0.5], '#f59e0b', '#16a34a'] } })
      m.on('click', 'scn-points', (e: maplibregl.MapLayerMouseEvent) => {
        const p = e.features?.[0]?.properties
        if (p) new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<strong>${p.nom}</strong><br>Remplissage ${Math.round(Number(p.remplissage) * 100)} %` +
          `${p.sature === true || p.sature === 'true' ? ' · saturé' : ''}<br>Origine : ${p.origine === 'synthetique' ? 'synthétique' : 'estimée'}`).addTo(m)
      })
      carte.current = m
      ;(m.getSource('scn') as maplibregl.GeoJSONSource).setData(donnees)
    })
    return () => { m.remove(); carte.current = null }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { (carte.current?.getSource('scn') as maplibregl.GeoJSONSource | undefined)?.setData(donnees) }, [donnees])
  return <div className="scn-carte" ref={div} />
}

function telecharger(nom: string, contenu: unknown) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(contenu, null, 1)], { type: 'application/geo+json' }))
  const a = Object.assign(document.createElement('a'), { href: url, download: nom })
  a.click()
  URL.revokeObjectURL(url)
}

export function ScenarioComparisonView({ a, b, points, tournees }: { a: ScenarioCalcule | null; b: ScenarioCalcule | null; points: PointZone[]; tournees: TourneeZone[] }) {
  const [filtre, setFiltre] = useState<Origine | ''>('')
  if (!a) return <section className="scn-vue panel"><h2>Comparaison des scénarios</h2>
    <p className="empty">Réglez les paramètres puis lancez le calcul. Figez ensuite un résultat comme référence (B) pour comparer.</p></section>
  const r = a.resultat
  const serie = (s: ScenarioCalcule | null, nom: string) => s?.resultat.series.find(x => x.nom === nom)
  const satures = r.geojson.features.filter(f => f.properties?.couche === 'points_regroupement' && f.properties?.sature)
  const inaccessibles = r.geojson.features.filter(f => f.properties?.couche === 'zones_affectees')
  return <section className="scn-vue">
    <div className="scn-entete panel">
      <div><h2>A : {a.libelle}</h2><small>{r.arrondissement} · {r.duree_jours} jours × {r.repetitions} tirages · graine {r.graine} · résultats <BadgeOrigine origine={r.origine} />
        · entrées <BadgeOrigine origine={r.origine_donnees_entree} />{a.horsLigne && <strong className="ko"> · API injoignable : calcul local approximatif</strong>}</small>
        <small className="scn-source">{r.source_donnees}</small></div>
      {b && <div><h2>B (figé) : {b.libelle}</h2><small>{b.resultat.arrondissement} · {b.resultat.duree_jours} j · <BadgeOrigine origine={b.resultat.origine} /></small></div>}
    </div>

    <div className="scn-kpis">{KPIS.map(k => {
      const va = r.kpis[k.cle], vb = b?.resultat.kpis[k.cle]
      const delta = va && vb ? va.moyenne - vb.moyenne : null
      const bon = delta === null || Math.abs(delta) < 1e-9 ? '' : (delta > 0) === (k.mieux === 'haut') ? 'ok' : 'ko'
      return <div className="scn-kpi panel" key={k.cle}><span>{k.titre}</span>
        <strong>{va ? fmt(va.moyenne, k.decimales) : '—'} <small>{k.unite}</small></strong>
        {va && <small>P10–P90 : {fmt(va.p10, k.decimales)} – {fmt(va.p90, k.decimales)}</small>}
        {delta !== null && <small className={bon}>vs B : {delta > 0 ? '+' : ''}{fmt(delta, k.decimales)} {k.unite}
          {vb && Math.abs(vb.moyenne) > 1e-9 ? ` (${delta > 0 ? '+' : ''}${fmt(100 * delta / vb.moyenne, 1)} %)` : ''}</small>}
        <BadgeOrigine origine={r.origine} /></div>
    })}</div>

    <div className="scn-diagnostic panel"><h3>Diagnostic de crise (déterministe)</h3>
      <ul>
        <li><strong>{satures.length}</strong> point(s) de regroupement saturé(s) en fin de période{satures.length ? ' : ' + satures.slice(0, 8).map(f => f.properties?.nom).join(', ') + (satures.length > 8 ? '…' : '') : ''}.</li>
        {inaccessibles.length > 0 && <li><strong>{inaccessibles.length}</strong> point(s) inaccessible(s) (pluies).</li>}
        <li>Camions disponibles en moyenne : <strong>{fmt(r.kpis.camions_disponibles_moyen?.moyenne ?? 0, 1)}</strong> · tournées non assurées : <strong>{fmt(r.kpis.tournees_non_assurees_total?.moyenne ?? 0)}</strong>.</li>
      </ul>
      <h4>Volumes non servis et motif exact</h4>
      {r.non_servis.length ? <table><thead><tr><th>Motif</th><th>Volume cumulé</th><th>Jours concernés</th></tr></thead><tbody>
        {r.non_servis.map(n => <tr key={n.motif}><td>{n.motif}</td><td className="nowrap">{fmt(n.volume_m3)} m³</td><td>{n.jours}</td></tr>)}</tbody></table>
        : <p>Aucun volume non servi.</p>}
      {r.journal.length > 0 && <details><summary>Journal des événements ({r.journal.length})</summary><ul>{r.journal.map((j, i) => <li key={i}>{j}</li>)}</ul></details>}
    </div>

    <div className="scn-courbes">{COURBES.map(c => <Courbe key={c.nom} titre={c.titre} a={serie(a, c.nom)} b={serie(b, c.nom)} />)}</div>

    <div className="panel scn-carte-bloc"><div className="between"><h3>Carte du scénario A</h3>
      <label>Origine des données <select value={filtre} onChange={e => setFiltre(e.target.value as Origine | '')}>
        <option value="">Toutes</option><option value="estimee">Estimées</option><option value="synthetique">Synthétiques</option><option value="terrain">Terrain</option></select></label></div>
      <CarteScenario resultat={r} points={points} tournees={tournees} filtre={filtre} />
      <small>Points : vert = remplissage &lt; 50 %, orange = &gt; 50 %, rouge = saturé, bleu = inaccessible (pluies) · lignes = tournées du plan par camion.</small>
    </div>

    <div className="scn-exports panel"><h3>Exports</h3>
      <button onClick={() => telecharger(`simulation_${r.arrondissement}_${r.origine_donnees_entree}.geojson`, r.geojson)}>Exporter la simulation en GeoJSON (origine {r.origine_donnees_entree === 'synthetique' ? 'synthétique' : 'estimée'})</button>
      <a className="button" href="/api/export/signalements_verifies.geojson" download>Signalements terrain vérifiés (GeoJSON)</a>
      <a className="button" href="/api/export/signalements_synthetiques.geojson" download>Signalements synthétiques de démonstration (GeoJSON)</a>
      <a className="button primary" href="#plan-arrondissement">Générer le plan opérationnel imprimable</a>
      <small>Les observations de terrain vérifiées et les données de démonstration sont toujours exportées dans des fichiers séparés.</small>
    </div>
  </section>
}
