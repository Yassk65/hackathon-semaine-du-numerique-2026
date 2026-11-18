import { useEffect, useState } from 'react'

export function PhotoSignalement({ id }: { id: string }) {
  const [tentative, reessayer] = useState(0)
  const [photo, setPhoto] = useState('')
  useEffect(() => {
    setPhoto('')
    const controle = new AbortController()
    let url = ''
    fetch('/api/signalements/' + encodeURIComponent(id) + '/photo', { signal: controle.signal })
      .then(async r => { if (!r.ok) throw Error(); return r.blob() })
      .then(blob => { if (!controle.signal.aborted) { url = URL.createObjectURL(blob); setPhoto(url) } })
      .catch(() => { if (!controle.signal.aborted) setPhoto('erreur') })
    return () => { controle.abort(); if (url) URL.revokeObjectURL(url) }
  }, [id, tentative])
  if (photo === 'erreur') return <div role="status" className="photo-state">Photo indisponible.
    <button onClick={() => reessayer(n => n+1)}>Réessayer</button></div>
  if (!photo) return <div role="status" className="photo-state">Chargement de la photo…</div>
  return <a className="verification-photo" href={photo} target="_blank" rel="noreferrer">
    <img src={photo} alt={'Photo du signalement ' + id.slice(0,8)} onError={() => setPhoto('erreur')} />
    <span>Ouvrir la photo en grand</span>
  </a>
}
