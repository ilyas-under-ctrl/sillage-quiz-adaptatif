import { createFileRoute } from '@tanstack/react-router'
import { Accueil } from '@/features/etudiant/accueil'

export const Route = createFileRoute('/_authenticated/_etudiant/')({
  component: Accueil,
})
