import { useQuery } from '@tanstack/react-query'
import { useAuthStore } from '@/stores/auth-store'
import { api } from '@/lib/api'
import type { Utilisateur } from '@/lib/types'

export const CLE_MOI = ['moi'] as const

/** Current user (GET /api/moi/), only while a token is present. */
export function useMoi() {
  const connecte = useAuthStore((s) => !!s.acces)
  return useQuery({
    queryKey: CLE_MOI,
    queryFn: async () => (await api.get<Utilisateur>('/api/moi/')).data,
    enabled: connecte,
    staleTime: 5 * 60 * 1000,
  })
}
