import { z } from 'zod'
import { createFileRoute, notFound } from '@tanstack/react-router'
import { PageUnite } from '@/features/etudiant/unite'

const searchSchema = z.object({
  onglet: z
    .enum(['lecons', 'essentiel', 'annales'])
    .optional()
    .catch(undefined),
})

export const Route = createFileRoute(
  '/_authenticated/_etudiant/parcours/$matiere/$chapitre'
)({
  validateSearch: searchSchema,
  beforeLoad: ({ params }) => {
    if (!['mathematiques', 'physique-chimie'].includes(params.matiere))
      throw notFound()
  },
  component: PageUnite,
})
