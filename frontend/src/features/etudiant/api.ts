import {
  type QueryClient,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { toast } from 'sonner'
import { useAuthStore } from '@/stores/auth-store'
import { api, messageErreur, statutHttp } from '@/lib/api'
import type {
  Annale,
  Apprenant,
  BadgeEtat,
  Classement,
  EtatRevisions,
  Fiche,
  Gamification,
  JourActivite,
  PatchApprenant,
  Parcours,
  Portee,
  ProfilErreurs,
  QuestionPublique,
  UniteDetail,
} from '@/lib/types'

/** Student-side endpoints of docs/produit_etudiant.md, section 5. */

export const CLE_APPRENANT = ['apprenant'] as const

export function useApprenant() {
  const connecte = useAuthStore((s) => !!s.acces)
  return useQuery({
    queryKey: CLE_APPRENANT,
    queryFn: async () => (await api.get<Apprenant>('/api/apprenant/')).data,
    enabled: connecte,
    staleTime: 30 * 1000,
  })
}

export function useModifierApprenant() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (patch: PatchApprenant) =>
      (await api.patch<Apprenant>('/api/apprenant/', patch)).data,
    onSuccess: (apprenant) => {
      queryClient.setQueryData(CLE_APPRENANT, apprenant)
    },
  })
}

export function useParcours(matiere: Portee) {
  return useQuery({
    queryKey: ['parcours', matiere],
    queryFn: async () =>
      (await api.get<Parcours>(`/api/parcours/${matiere}/`)).data,
  })
}

export function useUnite(matiere: string, chapitre: string) {
  return useQuery({
    queryKey: ['parcours', matiere, chapitre],
    queryFn: async () =>
      (
        await api.get<UniteDetail>(
          `/api/parcours/${matiere}/${encodeURIComponent(chapitre)}/`
        )
      ).data,
  })
}

export function useFiche(code: string) {
  return useQuery({
    queryKey: ['fiche', code],
    queryFn: async () =>
      (
        await api.get<Fiche>(
          `/api/chapitres/${encodeURIComponent(code)}/fiche/`
        )
      ).data,
    staleTime: 5 * 60 * 1000,
  })
}

export function useActivite(jours: number) {
  return useQuery({
    queryKey: ['activite', jours],
    queryFn: async () =>
      (
        await api.get<JourActivite[]>('/api/activite/', {
          params: { jours },
        })
      ).data,
  })
}

export function useBadges() {
  return useQuery({
    queryKey: ['badges'],
    queryFn: async () => (await api.get<BadgeEtat[]>('/api/badges/')).data,
  })
}

export function useProfilErreurs() {
  return useQuery({
    queryKey: ['profil-erreurs'],
    queryFn: async () =>
      (await api.get<ProfilErreurs>('/api/apprenant/erreurs/')).data,
  })
}

export function useRevisions() {
  return useQuery({
    queryKey: ['revisions'],
    queryFn: async () => (await api.get<EtatRevisions>('/api/revisions/')).data,
  })
}

export function useAnnales() {
  return useQuery({
    queryKey: ['annales'],
    queryFn: async () => (await api.get<Annale[]>('/api/annales/')).data,
  })
}

export function useClassement() {
  return useQuery({
    queryKey: ['classement', 'semaine'],
    queryFn: async () =>
      (
        await api.get<Classement>('/api/classement/', {
          params: { periode: 'semaine' },
        })
      ).data,
  })
}

export const CLE_FAVORIS = ['favoris'] as const

export function useFavoris(actif = true) {
  return useQuery({
    queryKey: CLE_FAVORIS,
    queryFn: async () =>
      (await api.get<QuestionPublique[]>('/api/favoris/')).data,
    enabled: actif,
  })
}

/** Star / unstar a question; keeps the favourites list and bank pages in sync. */
export function useBasculerFavori() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({ cle, favori }: { cle: string; favori: boolean }) => {
      if (favori) await api.post('/api/favoris/', { cle })
      else await api.delete(`/api/favoris/${encodeURIComponent(cle)}/`)
    },
    onSuccess: (_r, { cle, favori }) => {
      queryClient.setQueriesData<QuestionPublique>(
        { queryKey: ['question', cle] },
        (q) => (q ? { ...q, favori } : q)
      )
      queryClient.invalidateQueries({ queryKey: CLE_FAVORIS })
      queryClient.invalidateQueries({ queryKey: ['banque'] })
      toast.success(
        favori ? 'Ajoutée à tes favoris.' : 'Retirée de tes favoris.',
        { id: `favori-${cle}` }
      )
    },
    onError: (e) => {
      // Diagnostic-form questions cannot be starred (404): not an error for the student.
      if (statutHttp(e) === 404)
        toast.message('Cette question ne peut pas être ajoutée aux favoris.')
      else toast.error(messageErreur(e, 'Favori non enregistré.'))
    },
  })
}

/** Live top-bar update from the `gamification` block of a /repondre/ response. */
export function appliquerGamification(
  queryClient: QueryClient,
  g: Gamification
) {
  queryClient.setQueryData<Apprenant>(CLE_APPRENANT, (a) =>
    a
      ? {
          ...a,
          xp_total: g.xp_total,
          niveau: g.niveau,
          serie: {
            ...a.serie,
            actuelle: g.serie,
            aujourdhui_fait: true,
            record: Math.max(a.serie.record, g.serie),
          },
          aujourdhui: {
            ...a.aujourdhui,
            xp: g.aujourdhui_xp,
            objectif: g.objectif,
            objectif_atteint: g.objectif_atteint,
          },
        }
      : a
  )
}

/** Everything that may change once a session ends. */
export function invaliderProgression(queryClient: QueryClient) {
  for (const cle of [
    'apprenant',
    'parcours',
    'revisions',
    'activite',
    'badges',
    'classement',
    'annales',
    'tableau-de-bord',
  ])
    queryClient.invalidateQueries({ queryKey: [cle] })
}

/** Keys of the starred questions (fallback when a payload has no `favori`). */
export function useClesFavoris(): Set<string> {
  const { data } = useFavoris()
  return new Set((data ?? []).map((q) => q.cle))
}
