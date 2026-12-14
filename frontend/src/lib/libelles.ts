import type { Mode, Portee, RetourAdaptation, StatutQuestion } from './types'

/** θ in [-3, 3] mapped to a 0–100 scale. */
export function niveau(theta: number): number {
  const v = ((theta + 3) / 6) * 100
  return Math.round(Math.min(100, Math.max(0, v)))
}

/** Standard error on θ expressed in points of the 0–100 scale. */
export function incertitude(se: number): number {
  return Math.round((se / 6) * 100)
}

export function libelleNiveau(points: number): string {
  if (points < 20) return 'Débutant'
  if (points < 40) return 'En progression'
  if (points < 60) return 'Intermédiaire'
  if (points < 80) return 'Avancé'
  return 'Très avancé'
}

export const PORTEES: { id: Portee; libelle: string }[] = [
  { id: 'mathematiques', libelle: 'Mathématiques' },
  { id: 'physique-chimie', libelle: 'Physique-chimie' },
]

export const LIBELLE_MATIERE: Record<string, string> = {
  mathematiques: 'Mathématiques',
  'physique-chimie': 'Physique-chimie',
  physique: 'Physique',
  chimie: 'Chimie',
}

export const LIBELLE_MODE: Record<Mode, string> = {
  diagnostic: 'Test diagnostique',
  adaptatif: 'Évaluation adaptative',
  entrainement: 'Entraînement',
  chapitre: "Révision d'un chapitre",
  aleatoire: 'Baseline : aléatoire',
  staircase: 'Baseline : staircase',
  lecon: 'Leçon',
  revision: 'Révision',
  concours_blanc: 'Concours blanc',
}

export const LIBELLE_STATUT: Record<StatutQuestion, string> = {
  brouillon: 'Brouillon',
  a_valider: 'À valider',
  valide: 'Validée',
  rejete: 'Rejetée',
}

export const LIBELLE_TYPE: Record<string, string> = {
  qcm: 'QCM',
  reponse_courte: 'Réponse courte',
}

export const LIBELLE_RETOUR: Record<RetourAdaptation, string> = {
  trop_facile: 'Trop facile',
  adapte: 'Adapté',
  trop_difficile: 'Trop difficile',
}

export const LIBELLE_DIFFICULTE: Record<number, string> = {
  1: 'Très facile',
  2: 'Facile',
  3: 'Moyenne',
  4: 'Difficile',
  5: 'Très difficile',
}

export const LETTRES = ['A', 'B', 'C', 'D', 'E', 'F']

const formatDate = new Intl.DateTimeFormat('fr-FR', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})
const formatJour = new Intl.DateTimeFormat('fr-FR', {
  day: 'numeric',
  month: 'short',
})

export function dateCourte(iso: string): string {
  return formatDate.format(new Date(iso))
}

export function jour(iso: string): string {
  return formatJour.format(new Date(iso))
}

/** 75 000 ms -> "1 min 15 s" ; 8 000 -> "8 s". */
export function duree(ms: number | null | undefined): string {
  if (ms == null) return '—'
  const s = Math.round(ms / 1000)
  if (s < 60) return `${s} s`
  const m = Math.floor(s / 60)
  return `${m} min ${String(s % 60).padStart(2, '0')} s`
}

/** Seconds -> "m:ss" for a running timer. */
export function chrono(secondes: number): string {
  const m = Math.floor(secondes / 60)
  return `${m}:${String(secondes % 60).padStart(2, '0')}`
}

export function pourcent(v: number | null | undefined, decimales = 0): string {
  if (v == null) return '—'
  return `${v.toFixed(decimales).replace('.', ',')} %`
}

export function signe(n: number): string {
  return n > 0 ? `+${n}` : String(n)
}
