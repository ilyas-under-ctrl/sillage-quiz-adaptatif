import type {
  ConcoursCible,
  ObjectifXp,
  Portee,
  StatutUnite,
} from '@/lib/types'

export const OBJECTIFS: {
  xp: ObjectifXp
  nom: string
  detail: string
}[] = [
  { xp: 20, nom: 'Tranquille', detail: 'environ 5 min par jour' },
  { xp: 50, nom: 'Régulier', detail: 'environ 10 min par jour' },
  { xp: 100, nom: 'Sérieux', detail: 'environ 20 min par jour' },
  { xp: 150, nom: 'Intense', detail: 'environ 30 min par jour' },
]

export function nomObjectif(xp: number): string {
  return OBJECTIFS.find((o) => o.xp === xp)?.nom ?? `${xp} XP`
}

export const CIBLES: { valeur: ConcoursCible; libelle: string }[] = [
  { valeur: 'ENSA', libelle: 'ENSA' },
  { valeur: 'ENSAM', libelle: 'ENSAM' },
  { valeur: '', libelle: 'Les deux' },
]

export function libelleCible(c: ConcoursCible): string {
  return c ? c : 'ENSA et ENSAM'
}

export const MATIERES_PARCOURS: {
  id: Portee
  libelle: string
  court: string
}[] = [
  { id: 'mathematiques', libelle: 'Mathématiques', court: 'Maths' },
  {
    id: 'physique-chimie',
    libelle: 'Physique-chimie',
    court: 'Physique-chimie',
  },
]

export const LIBELLE_STATUT_UNITE: Record<StatutUnite, string> = {
  a_commencer: 'À commencer',
  en_cours: 'En cours',
  maitrisee: 'Maîtrisée',
}

/** Leitner intervals (days) per box, from the game rules. */
export const INTERVALLES_BOITE = [1, 2, 4, 8, 16]

/** "Bonjour" until 18 h, then "Bonsoir". */
export function salutation(date = new Date()): string {
  return date.getHours() >= 18 || date.getHours() < 5 ? 'Bonsoir' : 'Bonjour'
}

const formatNombre = new Intl.NumberFormat('fr-FR')

export function nombre(n: number): string {
  return formatNombre.format(n)
}

/** "2026-11-25" -> local Date at midnight (avoids UTC shifts). */
export function dateLocale(iso: string): Date {
  const [a, m, j] = iso.slice(0, 10).split('-').map(Number)
  return new Date(a, m - 1, j)
}

export function isoLocal(d: Date): string {
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const j = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${j}`
}

const formatJourLong = new Intl.DateTimeFormat('fr-FR', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
})
const formatJourCourt = new Intl.DateTimeFormat('fr-FR', {
  day: 'numeric',
  month: 'short',
})

export function jourLong(iso: string): string {
  return formatJourLong.format(dateLocale(iso))
}

export function jourCourt(iso: string): string {
  return formatJourCourt.format(dateLocale(iso))
}

export function pluriel(n: number, mot: string, motPluriel = `${mot}s`) {
  return `${nombre(n)} ${n > 1 ? motPluriel : mot}`
}

/** Subject of a session ("physique", "chimie"…) -> its course ("physique-chimie"). */
export function porteeDe(matiere: string): Portee {
  return matiere === 'mathematiques' ? 'mathematiques' : 'physique-chimie'
}

/** Error categories of the distractor diagnosis (same slugs as the pipeline taxonomy). */
export const CATEGORIES_ERREUR: Record<string, string> = {
  calcul: 'Erreur de calcul',
  signe: 'Erreur de signe',
  formule: 'Formule mal appliquée',
  unite: 'Unités et conversions',
  lecture_enonce: "Lecture de l'énoncé",
  notion: 'Notion confondue',
  hypothese: 'Hypothèse oubliée',
  approximation: 'Approximation abusive',
  raisonnement: 'Raisonnement incomplet',
  autre: 'Autre',
}

export function libelleCategorieErreur(c: string): string {
  return CATEGORIES_ERREUR[c] ?? c.replace(/_/g, ' ')
}
