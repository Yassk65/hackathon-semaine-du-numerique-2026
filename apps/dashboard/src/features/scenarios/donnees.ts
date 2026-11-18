// Accès à l'API de simulation, avec repli sur un jeu FACTICE pour Baskuy quand l'API Python est arrêtée.
import type { DefautsZone, DemandeSimulation, Evenement, ParametresSimulation, PointZone, ResultatSimulation, SerieJournaliere } from './types'

async function json<T>(chemin: string, options?: RequestInit): Promise<T> {
  const r = await fetch(chemin, options)
  if (!r.ok) {
    const corps = await r.json().catch(() => null)
    throw new Error(typeof corps?.detail === 'string' ? corps.detail : `${chemin} · HTTP ${r.status}`)
  }
  return r.json() as Promise<T>
}

export const apiScenarios = {
  defauts: (arrondissement: string) =>
    json<DefautsZone>('/api/simulations/parametres?arrondissement=' + encodeURIComponent(arrondissement)),
  lancer: (demande: DemandeSimulation) => json<ResultatSimulation>('/api/simulations/run', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(demande),
  }),
}

// ------------------------------------------------------------------ jeu factice (API arrêtée)

const CENTRE: [number, number] = [-1.5197, 12.3714]

export const PARAMETRES_FACTICES: ParametresSimulation = {
  arrondissement: 'Baskuy', population: 219000, taille_menage: 5, production_kg_hab_jour: 0.6, densite_kg_m3: 400,
  taux_abonnement: 0.4, prix_abonnement_fcfa: 1500, prix_reference_fcfa: 1500, propension_depot_sauvage: 0.35,
  nb_camions: 3, capacite_camion_t: 8, voyages_max_jour: 3, distance_voyage_km: 18, cout_km_fcfa: 900,
  cout_jour_camion_fcfa: 60000, cout_traitement_t_fcfa: 2000, taux_panne_journalier: 0.03, frequence_passage_jours: 2,
  capacite_point_m3: 30, capacite_precollecte_m3_jour: 2.4, abonnes_par_precollecteur: 150, seuil_rentabilite_abonnes: 80,
  budget_mensuel_fcfa: 36500000, laabal_capacite_m3_jour: 40.6, renfort_laabal: 0, location_active: false,
  cout_location_jour_fcfa: 180000, volume_depotoir_m3: 5, stock_sauvage_initial_m3: 3244, duree_jours: 90, repetitions: 5,
  graine: 42,
}

export const POINTS_FACTICES: PointZone[] = Array.from({ length: 12 }, (_, k) => {
  const angle = 2 * Math.PI * k / 12
  const r = 0.006 + 0.004 * (k % 3)
  return { nom: `Quartier fictif ${String(k + 1).padStart(2, '0')}`, lon: CENTRE[0] + r * Math.cos(angle),
    lat: CENTRE[1] + r * Math.sin(angle), population: 14000 + 2000 * (k % 4), origine: 'synthetique' as const }
})

export const DEFAUTS_FACTICES: DefautsZone = {
  parametres: PARAMETRES_FACTICES, zones: ['Toute la commune', 'Baskuy'], commune: 'Toute la commune',
  origine_donnees_entree: 'synthetique', source_donnees: 'Jeu factice intégré au tableau de bord (API arrêtée)',
  provisoires: ['population', 'taux_abonnement', 'prix_abonnement_fcfa', 'nb_camions', 'frequence_passage_jours',
    'budget_mensuel_fcfa', 'capacite_point_m3', 'laabal_capacite_m3_jour'],
  points: POINTS_FACTICES, tournees: [],
}

/** Petit générateur pseudo-aléatoire déterministe (même graine ⇒ mêmes courbes). */
function aleatoire(graine: number) {
  let s = graine >>> 0 || 1
  return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296 }
}

/** Approximation locale du moteur, pour garder l'interface démontrable sans API. Étiquetée « synthétique ». */
export function simulationFactice(demande: DemandeSimulation): ResultatSimulation {
  const p = demande.parametres
  const n = p.duree_jours
  const t = p.densite_kg_m3 / 1000
  const reps = Array.from({ length: p.repetitions }, (_, k) => {
    const hasard = aleatoire(p.graine + k)
    const ser: Record<string, number[]> = {}
    const pousser = (nom: string, v: number) => { (ser[nom] ??= []).push(v) }
    let stock = (p.stock_sauvage_initial_m3 ?? 3000)
    let abonnement = p.taux_abonnement
    let depenses = 0
    let collecteCumul = 0
    let budget = p.budget_mensuel_fcfa ?? 3e7
    let camionsRetires = 0
    for (let j = 1; j <= n; j++) {
      const actifs = demande.evenements.filter(e => e.jour <= j)
      const pluie = actifs.find((e): e is Extract<Evenement, { type: 'pluies' }> => e.type === 'pluies' && (e.fin == null || j <= e.fin))
      const panne = actifs.filter(e => e.type === 'panne' && j < e.jour + e.duree_jours).reduce((s, e) => s + (e.type === 'panne' ? e.camions : 0), 0)
      const quartiers = actifs.reduce((s, e) => s + (e.type === 'nouveau_quartier' ? e.population : 0), 0)
      for (const e of demande.evenements) if (e.type === 'budget' && e.jour === j) { budget *= e.facteur; camionsRetires += e.camions_retires }
      const pop = (p.population ?? 219000) + quartiers
      const prod = pop * p.production_kg_hab_jour * (pluie ? 1 + pluie.hausse_volumes : 1) / p.densite_kg_m3
      const camions = Math.max(0, (p.nb_camions ?? 3) - panne - camionsRetires - (hasard() < p.taux_panne_journalier * 3 ? 1 : 0))
      const capTransport = camions * p.capacite_camion_t / t * p.voyages_max_jour * (pluie ? 1 - pluie.baisse_vitesse : 1)
      const precollecte = Math.min(prod * abonnement, (pop / p.taille_menage * abonnement / p.abonnes_par_precollecteur) * p.capacite_precollecte_m3_jour)
      const collecte = Math.min(precollecte + prod * 0.05, capTransport)
      const sauvage = (prod - precollecte) * p.propension_depot_sauvage + Math.max(0, precollecte - collecte)
      const resorbe = Math.min(stock + sauvage, (p.laabal_capacite_m3_jour ?? 40) * (1 + p.renfort_laabal))
      stock += sauvage - resorbe
      depenses += camions * p.cout_jour_camion_fcfa + collecte / (p.capacite_camion_t / t) * p.distance_voyage_km * p.cout_km_fcfa
        + collecte * t * p.cout_traitement_t_fcfa + resorbe * 1500
      collecteCumul += collecte * t
      if (j % 7 === 0) abonnement += 0.25 * (Math.min(0.95, Math.max(0.02, p.taux_abonnement + 0.15 * (p.prix_reference_fcfa - p.prix_abonnement_fcfa) / p.prix_reference_fcfa)) - abonnement)
      pousser('produits_t', prod * t); pousser('precollectes_t', precollecte * t); pousser('collectes_t', collecte * t)
      pousser('resorbes_t', resorbe * t); pousser('sauvages_ajoutes_t', sauvage * t); pousser('stock_sauvage_t', stock * t)
      pousser('depotoirs_actifs', stock / p.volume_depotoir_m3); pousser('taux_abonnement_pct', abonnement * 100)
      pousser('couverture_pct', 100 * precollecte / prod); pousser('points_satures', Math.max(0, (precollecte - collecte) / p.capacite_point_m3))
      pousser('camions_disponibles', camions); pousser('tournees_non_assurees', panne); pousser('km', collecte / (p.capacite_camion_t / t) * p.distance_voyage_km)
      pousser('depenses_cumulees_fcfa', depenses); pousser('cout_par_tonne_fcfa', collecteCumul ? depenses / collecteCumul : 0)
      pousser('budget_utilise_pct', 100 * depenses / (budget / 30 * j))
    }
    return ser
  })
  const noms = Object.keys(reps[0])
  const quantile = (v: number[], q: number) => { const s = [...v].sort((a, b) => a - b); const i = (s.length - 1) * q; const b = Math.floor(i); return s[b] + (s[Math.min(b + 1, s.length - 1)] - s[b]) * (i - b) }
  const moyenne = (v: number[]) => v.reduce((a, b) => a + b, 0) / v.length
  const series: SerieJournaliere[] = noms.map(nom => ({ nom, unite: '', moyenne: [], p10: [], p90: [] }))
  series.forEach(s => { for (let j = 0; j < n; j++) { const v = reps.map(r => r[s.nom][j]); s.moyenne.push(moyenne(v)); s.p10.push(quantile(v, 0.1)); s.p90.push(quantile(v, 0.9)) } })
  const intervalle = (v: number[]) => ({ moyenne: moyenne(v), p10: quantile(v, 0.1), p90: quantile(v, 0.9) })
  const kpis: ResultatSimulation['kpis'] = {}
  for (const nom of ['produits_t', 'precollectes_t', 'collectes_t', 'resorbes_t', 'sauvages_ajoutes_t', 'km', 'tournees_non_assurees']) kpis[nom + '_total'] = intervalle(reps.map(r => r[nom].reduce((a, b) => a + b, 0)))
  for (const nom of ['stock_sauvage_t', 'depotoirs_actifs', 'taux_abonnement_pct', 'depenses_cumulees_fcfa', 'cout_par_tonne_fcfa', 'budget_utilise_pct']) kpis[nom + '_final'] = intervalle(reps.map(r => r[nom][n - 1]))
  for (const nom of ['couverture_pct', 'points_satures', 'camions_disponibles']) kpis[nom + '_moyen'] = intervalle(reps.map(r => moyenne(r[nom])))
  return {
    arrondissement: p.arrondissement, duree_jours: n, repetitions: p.repetitions, graine: p.graine, duree_calcul_s: 0,
    origine: 'synthetique', origine_donnees_entree: 'synthetique', source_donnees: DEFAUTS_FACTICES.source_donnees,
    kpis, series, journal: ['Calcul local approximatif : l’API de simulation est injoignable.'],
    non_servis: [{ motif: 'Ménages non abonnés sans solution de collecte', volume_m3: Math.round(kpis.sauvages_ajoutes_t_total.moyenne / t * 0.6), jours: n }],
    hypotheses: ['Approximation locale FICTIVE, uniquement pour démontrer l’interface sans le moteur Python.'],
    parametres: p, evenements: demande.evenements,
    geojson: { type: 'FeatureCollection', features: POINTS_FACTICES.map(pt => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [pt.lon, pt.lat] },
      properties: { couche: 'points_regroupement', nom: pt.nom, origine: 'synthetique', remplissage: 0.5, sature: false, accessible: true } })) },
  }
}
