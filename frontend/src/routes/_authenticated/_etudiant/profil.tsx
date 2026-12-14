import { createFileRoute } from '@tanstack/react-router'
import { PageProfil } from '@/features/etudiant/profil'

export const Route = createFileRoute('/_authenticated/_etudiant/profil')({
  component: PageProfil,
})
