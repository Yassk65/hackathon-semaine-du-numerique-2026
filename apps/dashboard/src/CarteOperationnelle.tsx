import { reserveA, usePeut } from './session'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { FeatureCollection } from 'geojson'
import { api, apiEvenements, type ParametresBase, type Plan, type Signalements } from './api'
import { Carte, type CouchesPlan, type GroupeCarte } from './Carte'
import { SituationCarte } from './SituationCarte'
import { usePlanCarte } from './usePlanCarte'
import { contient, nomZone, planLocal, secteurDe } from './secteurs'
import { type Evenements, geometries, nombreEvenements, surcharges } from './evenements'
import { type ModeCarte, PanneauEvenements } from './PanneauEvenements'
import { PanneauIA } from './PanneauIA'
import { PanneauPlan } from './PanneauPlan'
import { Icon, lib, nombre, useResource } from './ui'
import type { Map as CarteML } from 'maplibre-gl'
import { PanneauTournees } from './PanneauTournees'
import { LegendeCarte } from './LegendeCarte'
import { FicheSignalement } from './FicheSignalement'

interface Props {
  incident: boolean
  base: ParametresBase | null
  evts: Evenements
  setEvts: React.Dispatch<React.SetStateAction<Evenements>>
  zones?: FeatureCollection
  signalements?: Signalements
  scenario: string
  recharger: () => void
  plan: Plan | null
  surNouveauPlan: (plan: Plan) => void
}
const lireBaseReference = () => apiEvenements.parametres('reference')
export function CarteOperationnelle({ incident, base, evts, setEvts, zones, signalements, scenario, recharger, plan: dernier, surNouveauPlan }: Props) {
  const [jour, setJour] = useState(0)
  const [secteur, setSecteur] = useState('')
  const zone = zones?.features.find(f => nomZone(f) === secteur)
  const [groupe, setGroupe] = useState<GroupeCarte | null>(null)
  const surch = useMemo(() => surcharges(evts, base), [evts, base])
  const peutPlanifier = usePeut('planifier')
  const suivi = usePlanCarte(scenario, JSON.stringify(surch), !!base, peutPlanifier, dernier, surNouveauPlan)
  const plan = suivi.plan
  const local = useMemo(() => planLocal(plan, zone), [plan, zone])
  const refLocale = useMemo(() => planLocal(suivi.reference, zone), [suivi.reference, zone])
  const modifie = scenario !== 'reference' || Object.keys(surch).length > 0 || !!Object.keys(plan?.surcharges ?? {}).length
  const peutImporter = usePeut('importer')
  const [carte, setCarte] = useState<CarteML | null>(null)
  const [camion, choisirCamion] = useState('')
  const jourActif = local?.jours.find(j => j.jour === jour) ?? local?.jours[0]
  const tournees = jourActif?.tournees.filter(t => t.geometrie.length >= 2) ?? []
  const tournee = tournees.find(t => t.camion === camion) ?? tournees[0]
  const [mode, setMode] = useState<ModeCarte>('aucun')
  const [messageEvt, setMessageEvt] = useState('')
  const geo = useMemo(() => geometries({ ...evts, quartiers: [...(base?.quartiers_ajoutes ?? []), ...evts.quartiers] }), [evts, base])
  const paramRef = useResource('parametres-reference', lireBaseReference).data
  const nEvts = nombreEvenements(evts, base)
  const enAttente = nEvts > 0 && (!plan || plan.scenario !== scenario
    || JSON.stringify(plan.surcharges ?? {}) !== JSON.stringify(surch))
  async function cliquer(lon: number, lat: number) {
    if (mode === 'quartier') {
      setEvts(e => ({ ...e, brouillon: [...e.brouillon, [lon, lat]] }))
      return
    }
    if (mode === 'point') {
      let nom = ''
      setEvts(e => {
        nom = 'Point ajouté ' + ((e.points?.length ?? 0) + 1)
        return { ...e, points: [...(e.points ?? []), { nom, lon: +lon.toFixed(6), lat: +lat.toFixed(6), note: 'ajouté sur la carte' }] }
      })
      setMessageEvt('Point de regroupement ajouté : il sera toujours ouvert au prochain recalcul.')
      return
    }
    try {
      const t = await apiEvenements.troncon(lon, lat)
      setEvts(e => e.routes.some(r => r.way_id === t.way_id)
        ? { ...e, routes: e.routes.filter(r => r.way_id !== t.way_id) }
        : { ...e, routes: [...e.routes, t] })
      setMessageEvt(`Voie ${t.way_id} (${Math.round(t.longueur_m)} m) ajoutée ou retirée des routes fermées.`)
    } catch (err) {
      setMessageEvt(err instanceof Error ? err.message : String(err))
    }
  }
  const [couches, setCouches] = useState<CouchesPlan>({ points: true, tournees: true, nonServis: false })
  const [points, setPoints] = useState(false)
  const [limites, setLimites] = useState(true)
  const contours = useMemo(() => limites ? zone ? {type:'FeatureCollection' as const,features:[zone]} : zones ?? null : null,
    [limites,zone,zones])
  // Panneau des paramètres (flotte, pannes, pluies, budget…) ouvert d'emblée : les réglages doivent se voir.
  // Sur téléphone il recouvrirait toute la carte : fermé par défaut, ouvert d'un geste.
  const [ouvert, setOuvert] = useState(() => window.matchMedia('(min-width: 900px)').matches)
  const [thermique, setThermique] = useState(false)
  const [archives, setArchives] = useState(false)
  const [ids, setIds] = useState<string[]>([])
  const [reduit, setReduit] = useState(() => window.matchMedia('(max-width: 740px)').matches)
  const dossiers = useMemo(() => !zone || !signalements ? signalements : ({ ...signalements,
    features: signalements.features.filter(f => contient(zone.geometry, f.geometry.coordinates)) }), [signalements, zone])
  const visibles = useMemo(() => dossiers && ({ ...dossiers, features: dossiers.features.filter(f =>
    archives || !['rejete', 'fusionne'].includes(f.properties.statut)) }), [dossiers, archives])
  const voisins = ids.flatMap(id => visibles?.features.find(f => f.properties.id === id)?.properties ?? [])
  const dossier = points && !thermique && mode === 'aucun' ? voisins[0] : undefined
  useEffect(() => {
    const fermer = (e: KeyboardEvent) => { if (e.key === 'Escape') { setIds([]); setGroupe(null) } }
    window.addEventListener('keydown', fermer)
    return () => window.removeEventListener('keydown', fermer)
  }, [])
  useEffect(() => { setGroupe(null); setIds([]) }, [secteur, scenario, plan?.id, archives, points, mode])
  useEffect(() => { setCouches(c => ({ ...c, nonServis: modifie })) }, [modifie])
  function afficherMode(densite: boolean) {
    setThermique(densite); setPoints(true); setIds([]); setGroupe(null)
  }
  function selectionnerCamion(id: string) {
    choisirCamion(id); setReduit(false)
  }
  const [bilan, setBilan] = useState('')
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const features = signalements?.features
  const synthetique = zones?.features.some(f => f.properties?.origine === 'synthetique')
  async function importer(fichier: File) {
    setBusy(true)
    setBilan('')
    try {
      const r = await api.importer(fichier)
      setBilan(r.lisible ? [r.source, r.total + ' éléments', ...Object.entries(r.bilan ?? {}).map(([k,v]) => lib(k) + ' · ' + v)].join(' — ') : 'Fichier refusé · ' + r.message)
      recharger()
    } catch (e) { setBilan('Échec de l’import · ' + String(e)) }
    finally { setBusy(false) }
  }
  const flotte = (base?.flotte.types ?? []).map(t => {
    const total = evts.flotte?.[t.type] ?? t.nombre
    const panne = Math.min(total, evts.pannes[t.type] ?? t.en_panne)
    return { type:t.type, panne, total, disponibles:total-panne }
  })
  const idCamion = (type: string, n: number) => type + '-' + String(n).padStart(2,'0')
  const disponibles = flotte.filter(t => t.disponibles > 0)
  const cible = disponibles.find(t => jourActif?.tournees.some(v => v.camion === idCamion(t.type,t.disponibles))) ?? disponibles[0]
  const changements: string[] = []
  if (base && paramRef) {
    const comparer = (nom: string, avant: number, apres: number, unite: string) => {
      if (avant !== apres) changements.push(nom + ' · ' + nombre(avant) + ' → ' + nombre(apres) + ' ' + unite)
    }
    comparer('Flotte disponible', paramRef.flotte.types.reduce((s,t) => s+t.nombre-t.en_panne,0),
      flotte.reduce((s,t) => s+t.disponibles,0),'camions')
    comparer('Budget mensuel', paramRef.budget.mensuel_fcfa, evts.budgetMfcfa != null ? evts.budgetMfcfa*1e6 : base.budget.mensuel_fcfa,'FCFA')
    comparer('Population de base', paramRef.population.total, evts.population ?? base.population.total,'habitants')
    comparer('Abonnements', paramRef.abonnement.taux_initial*100, evts.abonnementPct ?? base.abonnement.taux_initial*100,'%')
    comparer('Intervalle de vidage', paramRef.frequences.vidage_points_jours, evts.vidageJours ?? base.frequences.vidage_points_jours,'jours')
    comparer('Points autorisés', paramRef.points_regroupement.nb_max, evts.nbMax ?? base.points_regroupement.nb_max,'points')
    if ((evts.saison ?? base.reseau.saison) !== paramRef.reseau.saison) changements.push('Saison des pluies')
    if (evts.fermerNonRevetu ?? base.reseau.fermer_non_revetu_pluies) changements.push('Voies non revêtues fermées en saison des pluies')
    if (evts.routes.length) changements.push(evts.routes.length + ' voie(s) fermée(s)')
    for (const q of [...base.quartiers_ajoutes,...evts.quartiers]) changements.push(q.nom + ' · +' + nombre(q.population) + ' habitants')
  }
  const deplacer = (centre: [number, number], zoom: number) => carte?.easeTo({center:centre,zoom})
  const selectionGroupe = groupe && !dossier && (!groupe.collecte || couches.points)
  const secteurDossier = dossier && visibles?.features.find(f => f.properties.id === dossier.id)?.geometry.coordinates
  return <><header className="workspace-title plan-title"><div><h1>{incident ? 'Tester une panne' : 'Tournées de collecte'}</h1>
    <p>{incident ? 'Rendez un camion indisponible pour mesurer les changements de desserte, de délai et de coût.' :
      'Choisissez un jour et un camion pour suivre sa tournée et consulter ses arrêts.'}</p></div>
    <a className="button" href={incident ? '#tournees' : '#impact'}>{incident ? 'Voir les tournées' : 'Tester une panne'}</a></header>
    <SituationCarte zones={zones} secteur={secteur} choisirSecteur={setSecteur} plan={local}
    reference={refLocale} jour={jourActif?.jour ?? 0} tournee={tournee} scenario={scenario} modifie={modifie}
    message={suivi.message} erreur={suivi.erreur} relancer={suivi.relancer} changements={changements}
    retablir={incident && peutPlanifier && Object.keys(evts.pannes).length ? () => setEvts(e => ({...e,pannes:{}})) : undefined}
    incident={incident && peutPlanifier && cible ? idCamion(cible.type,cible.disponibles) : undefined}
    indisponibles={flotte.flatMap(t => Array.from({length:t.panne}, (_,i) => idCamion(t.type,t.disponibles+i+1)))}
    injecter={() => { if (cible) setEvts(e => ({...e,pannes:{...e.pannes,[cible.type]:cible.panne+1}})) }} />
    <div className="map-workspace">
    <Carte arrondissements={contours} signalements={points ? visibles ?? null : null} thermique={thermique}
      surGroupe={g => { setIds([]); setGroupe(g); setOuvert(false) }}
      surSignalement={selection => { setIds(selection); setGroupe(null); if (selection.length) setOuvert(false) }}
      surCartePrete={setCarte} surCamion={selectionnerCamion} plan={local} jour={jour} couches={couches} evenements={geo} surClic={mode === 'aucun' ? null : (lon, lat) => void cliquer(lon, lat)} />
    {mode !== 'aucun' && <p className="mode-carte" role="status">{mode === 'route'
      ? 'Mode « route barrée » : cliquez sur une voie (un second clic la rouvre).'
      : mode === 'point' ? 'Mode « point de regroupement » : cliquez où installer un point, puis « Terminer ».'
      : 'Mode « nouveau quartier » : cliquez les sommets, puis « Ajouter le quartier ».'}</p>}

    <section className={"map-panel panel" + (ouvert ? " ouverte" : "")}>
      <button className="options-carte" aria-expanded={ouvert} onClick={() => { setOuvert(!ouvert); setIds([]) }}><Icon name="layers" />Options de carte</button>
      {ouvert && <><div className="mode-affichage" aria-label="Représentation des signalements">
        <button aria-pressed={points && !thermique} onClick={() => afficherMode(false)}>Repères</button>
        <button aria-pressed={points && thermique} onClick={() => afficherMode(true)}>Densité</button>
      </div>
        <section className="layer-list"><h2>Couches</h2>
          <label><input type="checkbox" checked={points} onChange={e => setPoints(e.target.checked)} />Signalements</label>
          <label><input type="checkbox" checked={archives} onChange={e => setArchives(e.target.checked)} />Inclure les rejetés et fusionnés</label>
          <label><input type="checkbox" checked={limites} onChange={e => setLimites(e.target.checked)} />Limites des arrondissements</label>
          {synthetique && <small>Limites synthétiques à vérifier sur le terrain.</small>}
        </section>
        <input ref={input} type="file" hidden accept=".geojson,.json,application/geo+json" onChange={e => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void importer(f) }} />
        <button className="primary wide" disabled={busy || !peutImporter} title={peutImporter ? undefined : reserveA('importer')} onClick={() => input.current?.click()}><Icon name="upload" />{busy ? 'Import en cours…' : 'Importer un GeoJSON'}</button>
        {bilan && <p className="notice" role="status">{bilan}</p>}
        <PanneauEvenements base={base} evenements={evts} changer={setEvts} mode={mode} choisirMode={setMode}
          message={messageEvt} enAttente={enAttente} scenario={scenario} />
        <PanneauPlan plan={plan} scenario={scenario} recalculer={suivi.relancer} enCours={!!suivi.message && !suivi.erreur} nbEvenements={nEvts} evenementsEnAttente={enAttente} jour={jour}
          choisirJour={setJour} couches={couches} changerCouches={setCouches} />
        <PanneauIA plan={plan} surNouveauPlan={p => { setJour(0); surNouveauPlan(p) }} />
      </>}
    </section>
    {!dossier && !selectionGroupe && <LegendeCarte signalements={points} densite={thermique} archives={archives} couches={plan ? couches : undefined}
      limites={limites && !!zones} camion={!!(tournee && couches.tournees && mode === 'aucun')}
      routesFermees={evts.routes.length > 0} quartiers={geo.features.some(f => ['quartier', 'sommet'].includes(f.properties?.role))} />}
    {selectionGroupe && groupe && <aside className="fiche-carte panel" aria-label="Détail du regroupement">
      <header className="between"><h2>{nombre(groupe.ids.length)} {groupe.collecte ? 'points de collecte' : 'signalements'}</h2>
        <button onClick={() => setGroupe(null)} aria-label="Fermer le regroupement">×</button></header>
      <p>{secteurDe(zones,...groupe.centre)} · centre du groupe</p>
      <button onClick={() => { deplacer(groupe.centre,groupe.zoom); setGroupe(null) }}>Zoomer sur le groupe</button>
      <ul className="membres-groupe">{groupe.ids.map(id => {
        const point = groupe.collecte ? local?.points.find(p => p.id === id) : null
        const sig = !groupe.collecte ? visibles?.features.find(f => f.properties.id === id) : null
        if (!point && !sig) return null
        return <li key={id}><button onClick={() => { setGroupe(null)
          if (sig) setIds([id]); else if (point) deplacer([point.lon,point.lat],17) }}>
          {sig ? 'D-'+id.slice(0,8) : id}<small>{sig ? lib(sig.properties.statut) : point?.zone}</small></button></li>
      })}</ul></aside>}
    {dossier && <FicheSignalement key={dossier.id} dossier={dossier} voisins={voisins} plan={plan} fermer={() => setIds([])}
      secteur={secteurDossier ? secteurDe(zones,secteurDossier[0],secteurDossier[1]) : 'Non renseigné'}
      file={(features ?? []).map(f => f.properties).filter(s => s.statut === 'a_verifier')}
      choisir={id => setIds([id, ...ids.filter(x => x !== id)])} />}
  </div>
  {local && <PanneauTournees plan={local} jour={jourActif} tournees={tournees} tournee={tournee} carte={carte}
    reduit={reduit} setReduit={setReduit} choisirJour={setJour} choisirCamion={choisirCamion}
    afficherTrajets={() => setCouches({ ...couches, tournees: true })} trajetsVisibles={couches.tournees} edition={mode !== 'aucun'} />}
  </>
}
