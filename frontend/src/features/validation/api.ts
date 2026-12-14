import { z } from 'zod'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { FileValidation } from '@/lib/types'

export const filtresFileSchema = z.object({
  statut: z.string().optional().catch(undefined),
  concours: z.string().optional().catch(undefined),
  matiere: z.string().optional().catch(undefined),
  filtre: z.string().optional().catch(undefined),
})

export type FiltresFile = z.infer<typeof filtresFileSchema>

/** Queue size requested: the bank holds ~100 questions, so one page covers it. */
const LIMITE = 500

export function useFileValidation(filtres: FiltresFile) {
  return useQuery({
    queryKey: ['validation', 'file', filtres],
    queryFn: async () =>
      (
        await api.get<FileValidation>('/api/validation/file/', {
          params: { ...filtres, limite: LIMITE },
        })
      ).data,
  })
}

export const LIBELLE_FILTRE: Record<string, string> = {
  desaccord_corrige: 'Désaccord avec le corrigé',
  desaccord_chapitre: 'Désaccord de chapitre',
  desaccord_resolution: 'Désaccord avec la résolution indépendante',
  signalees: 'Signalées',
}
