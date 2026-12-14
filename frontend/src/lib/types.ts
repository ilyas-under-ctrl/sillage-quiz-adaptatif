/** Shapes returned by the Django API (serializers.py and views.py of each app). */

export type Concours = 'ENSA' | 'ENSAM'
export type Portee = 'mathematiques' | 'physique-chimie'
export type MatiereId = 'mathematiques' | 'physique' | 'chimie'
export type TypeQuestion = 'qcm' | 'reponse_courte'
export type StatutQuestion = 'brouillon' | 'a_valider' | 'valide' | 'rejete'
export type Mode =
  | 'diagnostic'
  | 'adaptatif'
  | 'entrainement'
  | 'chapitre'
  | 'aleatoire'
  | 'staircase'
  | 'lecon'
  | 'revision'
  | 'concours_blanc'
export type RetourAdaptation = 'trop_facile' | 'adapte' | 'trop_difficile'

export interface Utilisateur {
  id: number
  username: string
  email: string
  first_name: string
  last_name: string
  role: string
  concours_vises: Concours[]
  filiere: string
  niveau_declare: number | null
  objectif_score: number | null
  peut_valider: boolean
  date_joined: string
}

export interface Jetons {
  access: string
  refresh: string
}

export interface Chapitre {
  code: string
  nom: string
  matiere: MatiereId
  ajout: boolean
  nb_questions?: number
}

export interface QuestionPublique {
  cle: string
  concours: Concours
  annee: number | null
  filiere: string
  matiere: MatiereId
  chapitre: string
  chapitre_nom: string
  type: TypeQuestion
  groupe: string
  contexte: string
  enonce: string
  options: string[]
  unite: string
  figure_url: string | null
  figure_description: string
  difficulte_estimee: number
  question_originale: string
  statut: StatutQuestion
  /** Present when the user is known (GET /api/questions/, /api/favoris/). */
  favori?: boolean
}

export type Provenance = 'corrige' | 'modele' | ''

export interface QuestionCorrigee extends QuestionPublique {
  bonne_reponse: number | null
  reponse: string
  reponse_numerique: number | null
  explication: string
  provenance_reponse: Provenance
}

export interface Similaire extends QuestionPublique {
  score: number
}

export interface Session {
  id: number
  mode: Mode
  mode_libelle: string
  matiere: string
  concours: '' | Concours
  chapitre: string | null
  forme: string
  nb_max: number
  debut: string
  fin: string | null
  termine: boolean
  theta: number | null
  se: number | null
  score: number | null
  score_bareme: number | null
  retour_adaptation: '' | RetourAdaptation
  question_courante: QuestionPublique | null
  nb_reponses: number
  degrade?: boolean
  /** Concours blanc: subject prefix, e.g. "ensa-2025-maths". */
  sujet?: string
  /** Concours blanc: official duration, otherwise null. */
  duree_minutes?: number | null
  /** XP earned in the session, bonus included; null while a mock exam or diagnostic is in progress. */
  xp?: number | null
  /** Finished concours blanc only. */
  classement?: ClassementSession | null
  /** Ended with « abandonner » (a handed-in concours blanc is also flagged). */
  abandonnee?: boolean
}

export interface ClassementSession {
  rang: number
  sur: number
  percentile: number
}

export interface ReponseSession {
  ordre: number
  question: QuestionCorrigee
  reponse_donnee: string
  correcte: boolean | null
  /** null while a mock exam or diagnostic is in progress (as correcte). */
  auto_evaluee: boolean | null
  temps_ms: number | null
  theta_apres: number | null
  se_apres: number | null
  /** Why the chosen wrong option is wrong; null during an unsubmitted mock exam or diagnostic. */
  diagnostic?: DiagnosticErreur | null
}

/** Likely mistake behind a wrong multiple-choice option (pipeline/diagnostiquer_distracteurs.py). */
export interface DiagnosticErreur {
  erreur: string
  categorie: string
  retour: string
}

/** GET /api/apprenant/erreurs/ */
export interface ProfilErreurs {
  nb_fausses: number
  nb_diagnostiquees: number
  categories: {
    categorie: string
    n: number
    part: number
    chapitres: { code: string; nom: string; n: number }[]
    exemples: {
      cle: string
      erreur: string
      retour: string
      chapitre: string
      date: string
    }[]
  }[]
}

export interface SessionDetail extends Session {
  reponses: ReponseSession[]
}

/** Response of POST /api/sessions/{id}/repondre/ */
export interface ResultatReponse {
  correcte: boolean | null
  auto_evaluation_requise: boolean
  message: string
  question: QuestionCorrigee
  points?: number
  theta?: number | null
  se?: number | null
  similaires?: Similaire[]
  session?: Session
  degrade?: boolean
  /** Absent while the answer awaits self-assessment. */
  gamification?: Gamification
  diagnostic?: DiagnosticErreur | null
}

export interface BadgeGagne {
  code: string
  nom: string
  icone: string
}

export interface Gamification {
  xp_gagne: number
  xp_session: number
  xp_total: number
  niveau: number
  niveau_monte: boolean
  serie: number
  aujourdhui_xp: number
  objectif: number
  objectif_atteint: boolean
  objectif_vient_d_etre_atteint: boolean
  nouveaux_badges: BadgeGagne[]
  bonus_fin: number
}

/** Response of POST /api/questions/{cle}/essayer/ */
export interface ResultatEssai {
  correcte: boolean | null
  auto_evaluation_requise: boolean
  message: string
  question: QuestionCorrigee
}

export interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface PointHistorique {
  date: string
  theta: number
  se: number
  session__mode: Mode
}

export interface MaitriseChapitre {
  code: string
  nom: string
  theta: number | null
  n?: number
  justes?: number
}

export interface GainDiagnostic {
  initial: number
  final: number
  gain: number
  hake: number | null
}

export interface BilanMatiere {
  theta: number | null
  se: number | null
  historique: PointHistorique[]
  chapitres: MaitriseChapitre[]
  points_faibles: MaitriseChapitre[]
  points_forts: MaitriseChapitre[]
  recommandation: MaitriseChapitre | null
  reponses: number
  taux_reussite: number | null
  sans_reponse: number
  temps_moyen_ms: number | null
  diagnostic: {
    faits: string[]
    prochaine_forme: string | null
    gain: GainDiagnostic | null
  }
  /** Expected official score on a 20-question paper; null without θ. */
  score_estime?: ScoreEstime | null
}

export interface ScoreEstime {
  bareme: number
  sur: number
  pourcentage: number
}

export interface TableauDeBord {
  matieres: Record<Portee, BilanMatiere>
  sessions_recentes: Session[]
}

/* ---------- Produit étudiant (docs/produit_etudiant.md) ---------- */

export type ConcoursCible = '' | Concours
export type ObjectifXp = 20 | 50 | 100 | 150
export type StatutUnite = 'a_commencer' | 'en_cours' | 'maitrisee'

export interface Recommandation {
  matiere: Portee
  chapitre: string
  nom: string
  lecon: number
}

export interface Apprenant {
  objectif_xp_jour: number
  date_concours: string | null
  jours_avant_concours: number | null
  concours_cible: ConcoursCible
  onboarding_fait: boolean
  xp_total: number
  niveau: number
  xp_niveau_actuel: number
  xp_niveau_suivant: number
  serie: {
    actuelle: number
    record: number
    aujourdhui_fait: boolean
    gels: number
  }
  aujourdhui: {
    xp: number
    objectif: number
    questions: number
    justes: number
    objectif_atteint: boolean
  }
  revisions_dues: number
  recommandation: Recommandation | null
}

export type PatchApprenant = Partial<
  Pick<
    Apprenant,
    'objectif_xp_jour' | 'date_concours' | 'concours_cible' | 'onboarding_fait'
  >
>

export interface Unite {
  code: string
  nom: string
  matiere: string
  ordre: number
  nb_questions: number
  repondues: number
  justes: number
  theta: number | null
  maitrise: number | null
  couronnes: number
  lecons_terminees: number
  lecons_total: number
  statut: StatutUnite
  recommandee: boolean
  fiche: boolean
}

export interface Parcours {
  matiere: Portee
  progression: number
  unites: Unite[]
}

export interface AnnaleChapitre {
  cle: string
  annee: number | null
  concours: Concours
  enonce: string
  difficulte_estimee: number
  repondue: boolean
  correcte: boolean | null
}

export interface UniteDetail extends Unite {
  annales: AnnaleChapitre[]
  historique: { date: string; theta: number }[]
}

export interface Fiche {
  code: string
  nom: string
  matiere: string
  titre: string
  statut: string
  auteur: string
  contenu: string
}

export interface JourActivite {
  date: string
  xp: number
  questions: number
  justes: number
  objectif_atteint: boolean
}

export interface BadgeEtat {
  code: string
  nom: string
  description: string
  icone: string
  obtenu: boolean
  date: string | null
  progression: { actuel: number; cible: number } | null
}

export interface EtatRevisions {
  dues: number
  total: number
  par_boite: Record<string, number>
  par_matiere: Record<string, number>
  prochaine_date: string | null
}

export interface Annale {
  sujet: string
  concours: Concours
  annee: number
  matiere: string
  matiere_libelle: string
  nb_questions: number
  duree_minutes: number
  meilleur_score: number | null
  meilleur_bareme: number | null
  tentatives: number
  derniere: string | null
}

export interface LigneClassement {
  rang: number
  nom: string
  xp: number
  niveau: number
  moi: boolean
}

export interface Classement {
  periode: string
  debut: string
  fin: string
  moi: { rang: number | null; xp: number } | null
  lignes: LigneClassement[]
}

/* ---------- Validation ---------- */

export interface QuestionValidation {
  id: number
  cle: string
  concours: Concours
  annee: number | null
  filiere: string
  origine: string
  type: TypeQuestion
  matiere: MatiereId
  chapitre: string
  chapitre_nom: string
  chapitre_suggere: string | null
  confiance_classement: number | null
  source_fichier: string
  source_page: number | null
  question_originale: string
  groupe: string
  contexte: string
  depend_de: string
  enonce: string
  options: string[]
  bonne_reponse: number | null
  reponse: string
  reponse_numerique: number | null
  tolerance: number
  unite: string
  reponse_corrige: string
  /** Independent ("blind") model solve, compared with the stored answer (validator views only). */
  solution?: string
  solution_reponse?: string
  verification_solution?: '' | 'accord' | 'desaccord' | 'incertain'
  provenance_reponse: Provenance
  explication: string
  figure_url: string | null
  figure_description: string
  /** Normalised [x0, y0, x1, y1] on the source page (absent on older backends). */
  figure_bbox?: number[] | null
  page_url: string | null
  difficulte_estimee: number
  a: number
  b: number
  c: number
  confiance_calibration: number
  nb_reponses: number
  confiance_extraction: number | null
  doublon_de: string
  forme: string
  statut: StatutQuestion
  annotateur: string
  notes: string
  priorite: number
  nb_signalements?: number
  modifie_le: string
}

export interface FileValidation {
  total: number
  questions: QuestionValidation[]
}

export interface CorrectionRegistre {
  id: number
  question: string
  validateur: string
  decision: 'confirme' | 'corrige' | 'rejete' | string
  champ: string
  valeur_proposee: unknown
  valeur_corrigee: unknown
  confiance: number | null
  source_decision: string
  commentaire: string
  date: string
}

export interface Signalement {
  id: number
  question: string
  utilisateur: string
  message: string
  cree_le: string
  traite: boolean
}

export interface DecisionIA {
  id: number
  date: string
  session_ref: string
  politique: string
  cle: string | null
  theta: number | null
  se: number | null
  confiance: number | null
  nb_candidats: number | null
  details: Record<string, unknown> | null
}

export interface Statistiques {
  questions: number
  par_statut: Record<string, number>
  par_concours: Record<string, number>
  par_matiere: Record<string, number>
  par_provenance: Record<string, number>
  par_type: Record<string, number>
  desaccords_corrige: number
  desaccords_chapitre: number
  doublons: number
  questions_relues: number
  questions_corrigees: number
  taux_correction_humaine: number | null
  corrections_par_champ: Record<string, number>
  confiance_extraction_moyenne: number | null
  utilisateurs_actifs: number
  reponses: number
  gain_moyen_diagnostic: number | null
  nb_gains: number
  retours_adaptation: Record<string, number>
  questions_problematiques: { cle: string; n: number; justes: number }[]
  signalements_ouverts: number
  service_ia: Record<string, unknown> | null
}
