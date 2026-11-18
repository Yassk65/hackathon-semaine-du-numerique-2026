import { createContext, useContext } from 'react'

export type Role = 'lecture' | 'laabal' | 'mairie' | 'admin'
export interface Utilisateur {
  id?: number
  identifiant: string
  nom: string
  role: Role
  actif?: boolean
  auth?: boolean // false : API lancée sans authentification (développement)
}

/** Actions de l'interface → rôles autorisés (miroir de backend/app/auth.py, qui reste seul juge). */
export const PERMISSIONS = {
  planifier: ['mairie', 'admin'],
  decider: ['laabal', 'admin'],
  importer: ['laabal', 'mairie', 'admin'],
  administrer: ['admin'],
} as const satisfies Record<string, readonly Role[]>
export type Action = keyof typeof PERMISSIONS

export const LIBELLES_ROLES: Record<Role, string> = {
  lecture: 'Lecture', laabal: 'Brigade Laabal', mairie: 'Mairie', admin: 'Administration',
}

const CLE = 'ouaga.session.v1' // sessionStorage : la session ne survit pas à la fermeture du navigateur

export const jeton = () => sessionStorage.getItem(CLE)

/** Ajoute le jeton à chaque appel /api/… et signale une session expirée (401). À appeler une seule fois. */
export function installerIntercepteur() {
  const origine = window.fetch.bind(window)
  window.fetch = async (entree: RequestInfo | URL, options: RequestInit = {}) => {
    const url = typeof entree === 'string' ? entree : entree instanceof URL ? entree.pathname : entree.url
    const api = url.startsWith('/api/') || url.startsWith(window.location.origin + '/api/')
    const j = jeton()
    if (api && j) {
      const entetes = new Headers(options.headers ?? (entree instanceof Request ? entree.headers : undefined))
      if (!entetes.has('Authorization')) entetes.set('Authorization', `Bearer ${j}`)
      options = { ...options, headers: entetes }
    }
    const reponse = await origine(entree, options)
    if (api && reponse.status === 401 && !url.includes('/api/auth/connexion')) {
      sessionStorage.removeItem(CLE)
      window.dispatchEvent(new Event('ouaga:deconnecte'))
    }
    return reponse
  }
}

export async function seConnecter(identifiant: string, motDePasse: string): Promise<Utilisateur> {
  const r = await fetch('/api/auth/connexion', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ identifiant, mot_de_passe: motDePasse }),
  })
  const corps = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(typeof corps.detail === 'string' ? corps.detail : `Connexion impossible (HTTP ${r.status})`)
  sessionStorage.setItem(CLE, corps.jeton)
  return corps.utilisateur
}

export async function sessionCourante(): Promise<Utilisateur | null> {
  const r = await fetch('/api/auth/moi')
  if (r.status === 401) return null
  if (!r.ok) throw new Error(`API injoignable (HTTP ${r.status})`)
  return r.json()
}

export async function seDeconnecter() {
  try { await fetch('/api/auth/deconnexion', { method: 'POST' }) } finally {
    sessionStorage.removeItem(CLE)
    window.dispatchEvent(new Event('ouaga:deconnecte'))
  }
}

export const SessionContext = createContext<Utilisateur | null>(null)

export function useSession() {
  return useContext(SessionContext)
}

export function usePeut(action: Action) {
  const u = useContext(SessionContext)
  return !!u && (PERMISSIONS[action] as readonly Role[]).includes(u.role)
}

export const reserveA = (action: Action) =>
  'Réservé : ' + (PERMISSIONS[action] as readonly Role[]).map(r => LIBELLES_ROLES[r]).join(', ')
