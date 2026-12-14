import { Outlet, createFileRoute, redirect } from '@tanstack/react-router'
import { useAuthStore } from '@/stores/auth-store'

export const Route = createFileRoute('/_authenticated')({
  beforeLoad: ({ location }) => {
    if (!useAuthStore.getState().acces) {
      throw redirect({
        to: '/connexion',
        search: { redirect: location.href },
      })
    }
  },
  component: Outlet,
})
