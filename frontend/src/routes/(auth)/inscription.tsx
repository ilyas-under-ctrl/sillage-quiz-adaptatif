import { createFileRoute, redirect } from '@tanstack/react-router'
import { useAuthStore } from '@/stores/auth-store'
import { Inscription } from '@/features/auth/inscription'

export const Route = createFileRoute('/(auth)/inscription')({
  beforeLoad: () => {
    if (useAuthStore.getState().acces) throw redirect({ to: '/' })
  },
  component: Inscription,
})
