import { createFileRoute } from '@tanstack/react-router'
import { PageProgres } from '@/features/etudiant/progres'

export const Route = createFileRoute('/_authenticated/_etudiant/progres')({
  component: PageProgres,
})
