import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { toast } from 'sonner'
import { api, messageErreur } from '@/lib/api'
import type { Chapitre, Mode, Session } from '@/lib/types'

export function useChapitres(matiere: string | undefined) {
  return useQuery({
    queryKey: ['chapitres', matiere ?? ''],
    queryFn: async () =>
      (
        await api.get<Chapitre[]>('/api/chapitres/', {
          params: matiere ? { matiere } : {},
        })
      ).data,
    staleTime: 10 * 60 * 1000,
  })
}

export type NouvelleSession = {
  mode: Mode
  /** Omitted for a concours blanc (deduced from `sujet`); "toutes" for a revision. */
  matiere?: string
  concours?: '' | 'ENSA' | 'ENSAM'
  chapitre?: string
  nb_max?: number
  /** Concours blanc subject, e.g. "ensa-2025-maths". */
  sujet?: string
}

/** POST /api/sessions/ then open the quiz reader. */
export function useDemarrerSession() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (corps: NouvelleSession) =>
      (await api.post<Session>('/api/sessions/', corps)).data,
    onSuccess: (session) => {
      queryClient.invalidateQueries({ queryKey: ['tableau-de-bord'] })
      navigate({ to: '/quiz/$id', params: { id: String(session.id) } })
    },
    onError: (e) => {
      toast.error(messageErreur(e, 'Impossible de démarrer la session.'))
    },
  })
}

export const cleSession = (id: string) => ['session', id] as const
