import { useEffect, useState } from 'react'
import App from './App'
import { seConnecter, sessionCourante, SessionContext, type Utilisateur } from './session'

/** Porte d'entrée : vérifie la session, affiche l'écran de connexion si besoin, puis l'application. */
export function Racine() {
  const [utilisateur, setUtilisateur] = useState<Utilisateur | null | undefined>(undefined)
  const [erreur, setErreur] = useState('')

  useEffect(() => {
    sessionCourante().then(setUtilisateur).catch(e => { setErreur(String(e.message ?? e)); setUtilisateur(null) })
    const perdue = () => setUtilisateur(null)
    window.addEventListener('ouaga:deconnecte', perdue)
    return () => window.removeEventListener('ouaga:deconnecte', perdue)
  }, [])

  if (utilisateur === undefined) return <p className="chargement-session" role="status">Vérification de la session…</p>
  if (utilisateur === null) return <EcranConnexion erreurInitiale={erreur} connecte={setUtilisateur} />
  return <SessionContext.Provider value={utilisateur}><App /></SessionContext.Provider>
}

function EcranConnexion({ connecte, erreurInitiale }: { connecte: (u: Utilisateur) => void; erreurInitiale: string }) {
  const [identifiant, setIdentifiant] = useState('')
  const [motDePasse, setMotDePasse] = useState('')
  const [erreur, setErreur] = useState(erreurInitiale)
  const [enCours, setEnCours] = useState(false)

  async function envoyer(e: React.FormEvent) {
    e.preventDefault()
    setEnCours(true)
    setErreur('')
    try { connecte(await seConnecter(identifiant.trim(), motDePasse)) } catch (x) {
      setErreur(x instanceof Error ? x.message : String(x))
      setMotDePasse('')
    } finally { setEnCours(false) }
  }

  return <main className="connexion">
    <form className="panel connexion-carte" onSubmit={e => void envoyer(e)}>
      <div className="brand"><span className="brand-icon" aria-hidden="true">♻</span>
        <div><strong>Assainissement de Ouaga</strong><small>Tableau de bord de la commune</small></div></div>
      <h1>Connexion</h1>
      <label>Identifiant<input autoComplete="username" value={identifiant} onChange={e => setIdentifiant(e.target.value)}
        required autoFocus /></label>
      <label>Mot de passe<input type="password" autoComplete="current-password" value={motDePasse}
        onChange={e => setMotDePasse(e.target.value)} required /></label>
      {erreur && <p className="notice error" role="alert">{erreur}</p>}
      <button className="primary wide" disabled={enCours || !identifiant || !motDePasse}>
        {enCours ? 'Connexion…' : 'Se connecter'}</button>
      <small className="note">Comptes créés par l’administration. Les agents de terrain utilisent l’application de signalement.</small>
    </form>
  </main>
}
