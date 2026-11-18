import { PhotoSignalement } from './PhotoSignalement'
import { reserveA, usePeut } from './session'
import { useCallback, useEffect, useState } from 'react'
import { api, type ActionLaabal, type Dossier, type Signalements } from './api'
import { Badge, date, Etat, Icon, lib, nombre, useResource } from './ui'

function Detail({ dossier: d, signalements, termine }: { dossier: Dossier; signalements?: Signalements; termine: (action: string) => void }) {
  const [motif, setMotif] = useState('')
  const [equipe, setEquipe] = useState('')
  const [cible, setCible] = useState('')
  const [busy, setBusy] = useState(false)
  const [erreur, setErreur] = useState('')
  const hist = useResource(d.id, useCallback(() => api.historique(d.id), [d.id]))
  const proches = (signalements?.features ?? []).filter(f => f.properties.id !== d.id && ['confirme','a_verifier'].includes(f.properties.statut)).map(f => {
    const [lon, lat] = f.geometry.coordinates
    const est = (lon - d.lon) * Math.cos(d.lat * Math.PI / 180) * 111195
    const nord = (lat - d.lat) * 111195
    return { ...f.properties, est, nord, metres: Math.hypot(est, nord) }
  }).filter(p => p.metres <= 30).sort((a,b) => a.metres-b.metres)
  async function decider(action: ActionLaabal) {
    setBusy(true)
    setErreur('')
    try {
      await api.decider(d.id, { decision: action, motif: motif.trim(), equipe: equipe.trim(), ...(action === 'fusionner' ? { cible_id: cible } : {}) })
      termine('Décision enregistrée pour le dossier ' + d.id.slice(0,8) + '.')
    } catch (e) { setErreur(String(e)) }
    finally { setBusy(false) }
  }
  const peutDecider = usePeut('decider')
  const valide = motif.trim().length >= 3 && !!equipe.trim() && !busy && peutDecider
  return <aside className="panel detail"><header><div className="between"><h2>Signalement #{d.id.slice(0,8)}</h2><Badge value="a_verifier" /></div>
    <p>{lib(d.type_depot)} · {lib(d.volume)} ({nombre(d.volume_m3)} m³)</p><Badge value={d.origine}/></header>
    {d.photo_recue ? <PhotoSignalement key={d.id} id={d.id} /> : <div className="photo-state"><Icon name="photo" />Aucune photo jointe</div>}
    <section><h3>Proximité · rayon de 30 m</h3><small>{d.lat.toFixed(5)}, {d.lon.toFixed(5)}</small>
      <a className="lien-carte" href={'#carte/' + encodeURIComponent(d.id)}>Afficher sur la carte →</a>
      <svg className="proximity" viewBox="-80 -40 160 80" role="img" aria-label={'Position du dossier et ' + proches.length + ' dossier(s) éligible(s) dans un rayon de 30 mètres'}>
        <path d="M-80 0h160 M0 -40v80" stroke="#d5dfd8" strokeDasharray="2 3" />
        <circle r="30" fill="#dcfce7" fillOpacity=".55" stroke="#82ae91" strokeDasharray="3 2" />
        {proches.map(p => <circle key={p.id} cx={p.est} cy={-p.nord} r="2.8" fill="#14532d"><title>{p.id}</title></circle>)}
        <circle r="3.6" fill="#d97706" stroke="white" strokeWidth="1.5" />
      </svg>
      {proches.length ? proches.map(p => <p key={p.id}>#{p.id.slice(0,8)} · {lib(p.type_depot)} · {Math.round(p.metres)} m</p>) : <p>{signalements ? 'Aucun dossier proche éligible à une fusion.' : 'Données de proximité indisponibles.'}</p>}</section>
    {d.motifs.length > 0 && <section><h3>Motifs de contrôle</h3>{d.motifs.map(m => <p key={m.code}>{m.message}</p>)}</section>}
    <section><h3>Historique des décisions</h3><Etat error={hist.error} loading={!hist.data} empty={hist.data?.length === 0 ? 'Aucune décision enregistrée.' : undefined} />
      {hist.data?.map((h,i) => <p key={i}>{date(h.decide_le)} · {h.equipe}<br/>{lib(h.decision)} · {h.motif}</p>)}</section>
    <label>Motif obligatoire<textarea maxLength={300} value={motif} onChange={e => setMotif(e.target.value)} placeholder="Justifier la décision (3 caractères minimum)" /></label>
    <label>Équipe<input maxLength={60} value={equipe} onChange={e => setEquipe(e.target.value)} placeholder="Nom de la brigade" /></label>
    {!!proches.length && <label>Fusionner avec<select value={cible} onChange={e => setCible(e.target.value)}><option value="">Choisir un dossier proche</option>{proches.map(p => <option key={p.id} value={p.id}>#{p.id.slice(0,8)} · {lib(p.type_depot)} · {Math.round(p.metres)} m</option>)}</select></label>}
    {!peutDecider && <p className="notice">{reserveA('decider')} : vous pouvez consulter le dossier, pas décider.</p>}
    <div className="actions"><button className="primary" disabled={!valide} onClick={() => void decider('confirmer')}>Confirmer</button>
      <button disabled={!valide || !cible} onClick={() => void decider('fusionner')}>Fusionner</button><button className="danger" disabled={!valide} onClick={() => void decider('rejeter')}>Rejeter</button></div>
    {erreur && <p role="alert" className="notice error">{erreur}</p>}
  </aside>
}

export function FileLaabal({ signalements, revision, recharger }: { signalements?: Signalements; revision: number; recharger: () => void }) {
  const { data, error } = useResource(String(revision), api.file)
  const [suspects, setSuspects] = useState(false)
  const [photo, setPhoto] = useState(false)
  const [origine, setOrigine] = useState('')
  const [selection, setSelection] = useState(() => window.location.hash.split('/')[1] ?? '')
  useEffect(() => {
    const suivreDossier = () => setSelection(window.location.hash.split('/')[1] ?? '')
    window.addEventListener('hashchange', suivreDossier)
    return () => window.removeEventListener('hashchange', suivreDossier)
  }, [])
  const [message, setMessage] = useState('')
  // Les signalements terrain (PWA) passent devant le jeu synthétique, à priorité égale ou non : ce sont eux que Laabal doit traiter.
  const rows = data?.filter(d => (!suspects || d.motifs.length > 0) && (!photo || !!d.photo_recue) && (!origine || d.origine === origine))
    .map((d, i) => [d, i] as const).sort(([a, i], [b, j]) => Number(b.origine === 'terrain') - Number(a.origine === 'terrain') || i - j).map(([d]) => d)
  const nbOrigine = (o: string) => data?.filter(d => d.origine === o).length ?? 0
  const selected = selection ? rows?.find(d => d.id === selection) : rows?.[0]
  return <div className="page"><header><h1>Vérifier les signalements</h1><p>La brigade Laabal examine chaque dossier avant de confirmer le dépôt, de le fusionner avec un doublon ou de le rejeter.</p></header>
    <div className="filters"><button className={!photo && !suspects && !origine ? 'active' : ''} onClick={() => { setPhoto(false); setSuspects(false); setOrigine('') }}>À vérifier ({data?.length ?? '…'})</button>
      <button aria-pressed={suspects} onClick={() => setSuspects(!suspects)}>Suspects</button><button aria-pressed={photo} onClick={() => { setPhoto(!photo); setSelection('') }}>Avec photo</button>
      <select aria-label="Filtrer par origine" value={origine} onChange={e => setOrigine(e.target.value)}><option value="">Toutes les origines</option>{['terrain','synthetique','estimee'].map(s => <option key={s} value={s}>{lib(s)} ({nbOrigine(s)})</option>)}</select></div>
    {message && <p className="notice" role="status">{message}</p>}
    <div className="split"><section className="panel queue"><div className="table-scroll"><table><thead><tr>{['Priorité','Dossier','Volume','Créé le','Origine','Motifs'].map(h => <th key={h} className={h === 'Volume' || h === 'Créé le' ? 'nowrap' : undefined}>{h}</th>)}</tr></thead><tbody>
      {rows?.map(d => <tr key={d.id} className={selected?.id === d.id ? 'selected' : ''} onClick={() => setSelection(d.id)}><td><strong>{nombre(d.score_priorite ?? 0)}</strong><meter min={0} max={data?.[0]?.score_priorite || 1} value={d.score_priorite ?? 0} /></td>
        <td><button className="text-button" aria-label={'Ouvrir le dossier ' + d.id} onClick={() => setSelection(d.id)}>#{d.id.slice(0,8)}</button><small className="type-dossier">{lib(d.type_depot)} {d.photo_recue && <span title="Photo reçue" aria-label="Photo reçue"><Icon name="photo" /></span>}</small></td><td className="nowrap">{lib(d.volume)}</td>
        <td className="nowrap">{date(d.cree_le)}</td><td><Badge value={d.origine}/></td><td>{d.motifs.map(m => <span className="reason" title={m.message} key={m.code}>{m.message || lib(m.code)}</span>)}{!d.motifs.length && '—'}</td></tr>)}
    </tbody></table></div><Etat error={error} loading={!data} empty={rows?.length === 0 ? 'Aucun signalement en attente pour cette sélection.' : undefined} /></section>
    {selected ? <Detail key={selected.id} dossier={selected} signalements={signalements} termine={msg => { setMessage(msg); setSelection(''); recharger() }} /> : <aside className="panel detail"><h2>Détail du signalement</h2><p>{selection && data ? 'Ce dossier ne figure plus dans cette sélection. Choisissez un autre signalement.' : 'Sélectionnez un dossier dans la liste.'}</p></aside>}</div>
  </div>
}
