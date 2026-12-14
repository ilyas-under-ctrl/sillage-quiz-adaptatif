import { createFileRoute } from '@tanstack/react-router'
import { Onboarding } from '@/features/etudiant/onboarding'

export const Route = createFileRoute('/_authenticated/bienvenue')({
  component: Onboarding,
})
