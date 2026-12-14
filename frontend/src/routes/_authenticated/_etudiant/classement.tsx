import { createFileRoute } from '@tanstack/react-router'
import { PageClassement } from '@/features/etudiant/classement'

export const Route = createFileRoute('/_authenticated/_etudiant/classement')({
  component: PageClassement,
})
