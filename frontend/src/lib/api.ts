import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { useAuthStore } from '@/stores/auth-store'

/** Base of the Django API. Empty = same origin (Vite proxies /api and /media in dev). */
export const API_BASE = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

/** Absolute URL for a relative media path returned by the API (/media/...). */
export function mediaUrl(
  chemin: string | null | undefined
): string | undefined {
  if (!chemin) return undefined
  if (/^https?:\/\//.test(chemin)) return chemin
  return `${API_BASE}${chemin.startsWith('/') ? '' : '/'}${chemin}`
}

export const api = axios.create({ baseURL: API_BASE })

api.interceptors.request.use((config) => {
  const acces = useAuthStore.getState().acces
  if (acces) config.headers.Authorization = `Bearer ${acces}`
  return config
})

const SANS_RAFRAICHISSEMENT = ['/api/auth/connexion/', '/api/auth/rafraichir/']

let rafraichissementEnCours: Promise<string> | null = null

/** One refresh at a time: concurrent 401s wait for the same promise. */
function rafraichir(): Promise<string> {
  if (!rafraichissementEnCours) {
    const { rafraichissement, setJetons } = useAuthStore.getState()
    rafraichissementEnCours = (async () => {
      if (!rafraichissement) throw new Error('Pas de jeton de rafraîchissement')
      const { data } = await axios.post<{ access: string; refresh?: string }>(
        `${API_BASE}/api/auth/rafraichir/`,
        { refresh: rafraichissement }
      )
      setJetons(data.access, data.refresh)
      return data.access
    })().finally(() => {
      rafraichissementEnCours = null
    })
  }
  return rafraichissementEnCours
}

/** Called when the session cannot be renewed (set by main.tsx to redirect). */
let surSessionExpiree: () => void = () => {}
export function onSessionExpiree(fn: () => void) {
  surSessionExpiree = fn
}

api.interceptors.response.use(undefined, async (error: AxiosError) => {
  const config = error.config as
    | (InternalAxiosRequestConfig & { _reessai?: boolean })
    | undefined
  const url = config?.url ?? ''
  if (
    error.response?.status === 401 &&
    config &&
    !config._reessai &&
    !SANS_RAFRAICHISSEMENT.some((u) => url.endsWith(u))
  ) {
    config._reessai = true
    try {
      const acces = await rafraichir()
      config.headers.Authorization = `Bearer ${acces}`
      return api(config)
    } catch {
      useAuthStore.getState().reset()
      surSessionExpiree()
    }
  }
  return Promise.reject(error)
})

/**
 * Human-readable message from a DRF error:
 * {detail}, {champ: "msg"}, {champ: ["msg"]}, or a plain string.
 */
export function messageErreur(
  error: unknown,
  defaut = 'Une erreur est survenue.'
): string {
  if (error instanceof AxiosError) {
    const data = error.response?.data as unknown
    if (!error.response) return 'Serveur injoignable. Vérifie ta connexion.'
    if (
      typeof data === 'string' &&
      data.trim() &&
      data.length < 300 &&
      !data.trimStart().startsWith('<')
    )
      return data.trim()
    if (data && typeof data === 'object') {
      const morceaux: string[] = []
      for (const [cle, valeur] of Object.entries(
        data as Record<string, unknown>
      )) {
        const texte = Array.isArray(valeur)
          ? valeur.map(String).join(' ')
          : typeof valeur === 'string'
            ? valeur
            : null
        if (!texte) continue
        morceaux.push(
          cle === 'detail' || cle === 'non_field_errors'
            ? texte
            : `${cle} : ${texte}`
        )
      }
      if (morceaux.length) return morceaux.join(' · ')
    }
    if ([502, 503, 504].includes(error.response.status))
      return 'Serveur indisponible pour le moment. Réessaie dans un instant.'
    if (error.response.status >= 500)
      return 'Erreur du serveur. Réessaie plus tard.'
  }
  return defaut
}

export function statutHttp(error: unknown): number | undefined {
  return error instanceof AxiosError ? error.response?.status : undefined
}
