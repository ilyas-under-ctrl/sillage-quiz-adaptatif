import { create } from 'zustand'

/**
 * JWT tokens, kept in localStorage so a reload keeps the session.
 * The access token is short-lived; `api.ts` refreshes it on 401.
 */
const CLE_ACCES = 'kdd.acces'
const CLE_RAFRAICHISSEMENT = 'kdd.rafraichissement'

function lire(cle: string): string {
  try {
    return localStorage.getItem(cle) ?? ''
  } catch {
    return ''
  }
}

function ecrire(cle: string, valeur: string) {
  try {
    if (valeur) localStorage.setItem(cle, valeur)
    else localStorage.removeItem(cle)
  } catch {
    // Stockage indisponible (navigation privée) : la session reste en mémoire.
  }
}

interface AuthState {
  acces: string
  rafraichissement: string
  setJetons: (acces: string, rafraichissement?: string) => void
  reset: () => void
}

export const useAuthStore = create<AuthState>()((set) => ({
  acces: lire(CLE_ACCES),
  rafraichissement: lire(CLE_RAFRAICHISSEMENT),
  setJetons: (acces, rafraichissement) => {
    ecrire(CLE_ACCES, acces)
    if (rafraichissement !== undefined)
      ecrire(CLE_RAFRAICHISSEMENT, rafraichissement)
    set((s) => ({
      acces,
      rafraichissement: rafraichissement ?? s.rafraichissement,
    }))
  },
  reset: () => {
    ecrire(CLE_ACCES, '')
    ecrire(CLE_RAFRAICHISSEMENT, '')
    set({ acces: '', rafraichissement: '' })
  },
}))
