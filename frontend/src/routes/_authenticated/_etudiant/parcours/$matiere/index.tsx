import { createFileRoute, notFound } from '@tanstack/react-router'
import { PageParcours } from '@/features/etudiant/parcours'

export const Route = createFileRoute(
  '/_authenticated/_etudiant/parcours/$matiere/'
)({
  beforeLoad: ({ params }) => {
    if (!['mathematiques', 'physique-chimie'].includes(params.matiere))
      throw notFound()
  },
  component: PageParcours,
})
