import { useCallback, useState } from 'react'
import { LIBELLES_ROLES, type Role, type Utilisateur, useSession } from './session'
import { Etat, useResource } from './ui'

const ROLES: Role[] = ['lecture', 'laabal', 'mairie', 'admin']

async function appel<T>(chemin: string, methode = 'GET', corps?: unknown): Promise<T> {
  const r = await fetch(chemin, { method: methode, headers: corps ? { 'Content-Type': 'application/json' } : undefined,
    body: corps ? JSON.stringify(corps) : undefined })
  const donnees = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(typeof donnees.detail === 'string' ? donnees.detail : `HTTP ${r.status}`)
  return donnees
}

/** Gestion des comptes du tableau de bord (rôle administration). */
export function Comptes() {
  const moi = useSession()
  const [revision, setRevision] = useState(0)
  const liste = useResource(String(revision), useCallback(() => appel<Utilisateur[]>('/api/utilisateurs'), []))
  const [nouveau, setNouveau] = useState({ identifiant: '', nom: '', role: 'lecture' as Role, mot_de_passe: '' })
  const [message, setMessage] = useState('')

  async function agir(action: () => Promise<unknown>, ok: string) {
    setMessage('')
    try { await action(); setMessage(ok); setRevision(n => n + 1) } catch (e) { setMessage('Erreur · ' + (e as Error).message) }
  }

  return <div className="page"><header><h1>Comptes</h1>
    <p>Rôles : <b>Lecture</b> voit tout et peut simuler · <b>Brigade Laabal</b> décide des signalements ·
      <b> Mairie</b> recalcule le plan et saisit les événements · <b>Administration</b> fait tout et gère les comptes.</p></header>
    {message && <p className="notice" role="status">{message}</p>}
    <section className="panel padded"><h2>Nouveau compte</h2>
      <form className="filters" onSubmit={e => { e.preventDefault(); void agir(async () => {
        await appel('/api/utilisateurs', 'POST', nouveau)
        setNouveau({ identifiant: '', nom: '', role: 'lecture', mot_de_passe: '' })
      }, 'Compte créé.') }}>
        <input aria-label="Identifiant" placeholder="Identifiant" value={nouveau.identifiant} required
          onChange={e => setNouveau({ ...nouveau, identifiant: e.target.value })} />
        <input aria-label="Nom" placeholder="Nom affiché" value={nouveau.nom} onChange={e => setNouveau({ ...nouveau, nom: e.target.value })} />
        <select aria-label="Rôle" value={nouveau.role} onChange={e => setNouveau({ ...nouveau, role: e.target.value as Role })}>
          {ROLES.map(r => <option key={r} value={r}>{LIBELLES_ROLES[r]}</option>)}</select>
        <input aria-label="Mot de passe" type="password" placeholder="Mot de passe (10 caractères min.)" minLength={10} required
          autoComplete="new-password" value={nouveau.mot_de_passe} onChange={e => setNouveau({ ...nouveau, mot_de_passe: e.target.value })} />
        <button className="primary">Créer</button>
      </form></section>
    <section className="panel"><Etat error={liste.error} loading={!liste.data} />
      {liste.data && <div className="table-scroll"><table><thead><tr><th>Identifiant</th><th>Nom</th><th>Rôle</th><th>État</th><th>Actions</th></tr></thead>
        <tbody>{liste.data.map(u => <tr key={u.id}><td><code>{u.identifiant}</code>{u.id === moi?.id && ' (vous)'}</td><td>{u.nom}</td>
          <td><select aria-label={`Rôle de ${u.identifiant}`} value={u.role}
            onChange={e => void agir(() => appel(`/api/utilisateurs/${u.id}`, 'PATCH', { role: e.target.value }), 'Rôle modifié (sessions du compte fermées).')}>
            {ROLES.map(r => <option key={r} value={r}>{LIBELLES_ROLES[r]}</option>)}</select></td>
          <td>{u.actif ? 'Actif' : 'Désactivé'}</td>
          <td><button onClick={() => void agir(() => appel(`/api/utilisateurs/${u.id}`, 'PATCH', { actif: !u.actif }),
            u.actif ? 'Compte désactivé.' : 'Compte réactivé.')}>{u.actif ? 'Désactiver' : 'Réactiver'}</button>{' '}
            <button onClick={() => {
              const mdp = window.prompt(`Nouveau mot de passe pour ${u.identifiant} (10 caractères min.)`)
              if (mdp) void agir(() => appel(`/api/utilisateurs/${u.id}`, 'PATCH', { mot_de_passe: mdp }), 'Mot de passe changé.')
            }}>Nouveau mot de passe</button></td></tr>)}</tbody></table></div>}
    </section></div>
}
