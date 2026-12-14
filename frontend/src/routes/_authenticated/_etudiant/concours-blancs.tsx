import { z } from 'zod'
import { createFileRoute } from '@tanstack/react-router'
import { PageConcoursBlancs } from '@/features/etudiant/concours-blancs'

const searchSchema = z.object({
  concours: z.enum(['ENSA', 'ENSAM']).optional().catch(undefined),
  matiere: z
    .enum(['mathematiques', 'physique-chimie'])
    .optional()
    .catch(undefined),
})

export const Route = createFileRoute(
  '/_authenticated/_etudiant/concours-blancs'
)({
  validateSearch: searchSchema,
  component: PageConcoursBlancs,
})
