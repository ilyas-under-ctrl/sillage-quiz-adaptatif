import { useLayoutEffect } from 'react'

/**
 * Marks <html> as the student app while mounted (scoped Sillage tokens).
 * A layout effect, so the warm paper is in place before the first paint.
 */
export function useEspaceEtudiant() {
  useLayoutEffect(() => {
    const racine = document.documentElement
    racine.dataset.espace = 'etudiant'
    return () => {
      delete racine.dataset.espace
    }
  }, [])
}
