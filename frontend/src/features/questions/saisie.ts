export type Saisie =
  | { type: 'option'; index: number }
  | { type: 'texte'; texte: string }
  | { type: 'nsp' }
  | null

/** Value sent to the API: option index, text, or "" for "je ne sais pas". */
export function valeurReponse(saisie: Saisie): string | null {
  if (!saisie) return null
  if (saisie.type === 'option') return String(saisie.index)
  if (saisie.type === 'texte') return saisie.texte.trim() || null
  return ''
}

export function saisieComplete(saisie: Saisie): boolean {
  return valeurReponse(saisie) !== null
}
