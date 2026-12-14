import { createFileRoute } from '@tanstack/react-router'
import { PageRevisions } from '@/features/etudiant/revisions'

export const Route = createFileRoute('/_authenticated/_etudiant/revisions')({
  component: PageRevisions,
})
