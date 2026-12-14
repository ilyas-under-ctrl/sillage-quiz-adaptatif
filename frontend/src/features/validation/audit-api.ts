import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'

export type Verdict = 'oui' | 'non' | 'incertain'

export interface ResumeAudit {
  id: number
  nom: string
  graine: number
  cree_le: string
}

export interface ProgressionAudit {
  audit: ResumeAudit
  elements: number
  doubles: number
  revues_attendues: number
  revues_terminees: number
  mes_revues: number
  mon_temps_secondes: number
  restant_pour_moi: number
}

/** Revealed only after the reviewer's own answer is recorded. */
export interface Revelation {
  bonne_reponse: number | null
  reponse: string
  reponse_numerique: number | null
  explication: string
  solution: string
  solution_reponse: string
  verification_solution: '' | 'accord' | 'desaccord' | 'incertain'
  chapitre: string
  chapitre_nom: string
  strate: string
  ma_reponse: { option: number | null; texte: string; ne_sait_pas: boolean }
  concorde_auto: boolean | null
}

export interface ElementAudit {
  id: number
  ordre: number
  double: boolean
  cle: string
  concours: string
  annee: number | null
  filiere: string
  matiere: string
  groupe: string
  source_fichier: string
  source_page: number | null
  question_originale: string
  figure_url: string | null
  figure_description: string
  figure_bbox: number[] | null
  page_url: string | null
  type: 'qcm' | 'reponse_courte'
  enonce: string
  contexte: string
  options: string[]
  unite: string
  etape: 'aveugle' | 'verdict'
  revelation: Revelation | null
}

export interface SuivantAudit {
  element: ElementAudit | null
  progression: ProgressionAudit
}

export interface ReponseAveugle {
  reponse_option?: number | null
  reponse_texte?: string
  ne_sait_pas?: boolean
}

export interface VerdictAudit {
  enonce_fidele: 'oui' | 'non'
  reponse_correcte: Verdict
  chapitre_correct: 'oui' | 'non'
  chapitre_corrige?: string
  concorde?: boolean | null
  corrections?: Record<string, unknown>
  commentaire?: string
  duree_secondes?: number
}

export interface Taux {
  n: number
  erreurs: number
  taux: number | null
  ic95: [number, number] | null
}

export interface TauxPondere {
  taux: number | null
  ic95: [number, number] | null
  n_efficace: number | null
  couverture: number
}

export interface ResultatAspect {
  brut: Taux
  pondere: TauxPondere
  incertains: number
  par_matiere: Record<string, Taux & { pondere: TauxPondere }>
  par_strate: Record<string, Taux & { incertains: number; population: number }>
}

export type Aspect = 'enonce' | 'reponse' | 'chapitre'

export interface ResultatsAudit {
  audit: ResumeAudit
  elements: number
  elements_relus: number
  revues_terminees: number
  doubles_complets: number
  duree_mediane_secondes: number | null
  aspects: Record<Aspect, ResultatAspect>
  accord_inter_juges: Record<
    Aspect,
    { n: number; accord: number | null; kappa: number | null }
  >
  reponse_aveugle: Omit<Taux, 'erreurs'> & {
    concordances: number
    ne_sait_pas: number
    par_type: Record<'qcm' | 'reponse_courte', Taux>
  }
}

const CLE = ['validation', 'audit'] as const

export function useSuivantAudit() {
  return useQuery({
    queryKey: [...CLE, 'suivant'],
    queryFn: async () =>
      (await api.get<SuivantAudit>('/api/validation/audit/suivant/')).data,
    // The served item is reserved for this reviewer: never refetch behind their back.
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
  })
}

export function useResultatsAudit() {
  return useQuery({
    queryKey: [...CLE, 'resultats'],
    queryFn: async () =>
      (await api.get<ResultatsAudit>('/api/validation/audit/resultats/')).data,
    retry: false,
  })
}

export function useReponseAveugle(id: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (donnees: ReponseAveugle) =>
      (
        await api.post<{ element: ElementAudit }>(
          `/api/validation/audit/elements/${id}/aveugle/`,
          donnees
        )
      ).data,
    onSuccess: ({ element }) =>
      queryClient.setQueryData<SuivantAudit>([...CLE, 'suivant'], (old) =>
        old ? { ...old, element } : old
      ),
  })
}

export function useVerdictAudit(id: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (donnees: VerdictAudit) =>
      (
        await api.post<{ ok: boolean; progression: ProgressionAudit }>(
          `/api/validation/audit/elements/${id}/verdict/`,
          donnees
        )
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [...CLE] })
      queryClient.invalidateQueries({ queryKey: ['validation', 'registre'] })
    },
  })
}

export const LIBELLE_ASPECT: Record<Aspect, string> = {
  enonce: 'Énoncé fidèle au scan',
  reponse: 'Réponse stockée correcte',
  chapitre: 'Chapitre correct',
}

export const LIBELLE_VERIFICATION: Record<string, string> = {
  accord: 'résolution indépendante d’accord',
  desaccord: 'résolution indépendante en désaccord',
  incertain: 'résolution indépendante non tranchée',
  vide: 'non vérifiée',
  '': 'non vérifiée',
}

/** "0,0 % [0,0 ; 2,5]" from proportions. */
export function tauxIc(taux: number | null, ic: [number, number] | null) {
  if (taux == null) return '—'
  const p = (v: number) => (v * 100).toFixed(1).replace('.', ',')
  return ic ? `${p(taux)} % [${p(ic[0])} ; ${p(ic[1])}]` : `${p(taux)} %`
}

export function duree(secondes: number | null | undefined) {
  if (secondes == null) return '—'
  if (secondes < 60) return `${secondes} s`
  const minutes = Math.round(secondes / 60)
  return minutes < 60
    ? `${minutes} min`
    : `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, '0')}`
}
