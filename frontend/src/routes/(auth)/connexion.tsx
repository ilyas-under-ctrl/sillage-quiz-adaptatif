import { z } from 'zod'
import { createFileRoute, redirect } from '@tanstack/react-router'
import { useAuthStore } from '@/stores/auth-store'
import { Connexion } from '@/features/auth/connexion'

const searchSchema = z.object({
  redirect: z.string().optional().catch(undefined),
})

export const Route = createFileRoute('/(auth)/connexion')({
  validateSearch: searchSchema,
  beforeLoad: () => {
    if (useAuthStore.getState().acces) throw redirect({ to: '/' })
  },
  component: Connexion,
})
