import { z } from 'zod'
import { createFileRoute } from '@tanstack/react-router'
import { Banque } from '@/features/banque'

const searchSchema = z.object({
  matiere: z.string().optional().catch(undefined),
  concours: z.enum(['ENSA', 'ENSAM']).optional().catch(undefined),
  chapitre: z.string().optional().catch(undefined),
  annee: z.coerce.number().int().optional().catch(undefined),
  difficulte: z.coerce.number().int().min(1).max(5).optional().catch(undefined),
  type: z.enum(['qcm', 'reponse_courte']).optional().catch(undefined),
  recherche: z.string().optional().catch(undefined),
  page: z.coerce.number().int().min(1).optional().catch(undefined),
  favoris: z.boolean().optional().catch(undefined),
  erreurs: z.boolean().optional().catch(undefined),
})

export const Route = createFileRoute('/_authenticated/_etudiant/banque/')({
  validateSearch: searchSchema,
  component: Banque,
})
