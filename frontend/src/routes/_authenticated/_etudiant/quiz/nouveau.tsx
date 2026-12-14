import { z } from 'zod'
import { createFileRoute } from '@tanstack/react-router'
import { NouveauQuiz } from '@/features/quiz/nouveau'

const searchSchema = z.object({
  mode: z
    .enum([
      'diagnostic',
      'adaptatif',
      'entrainement',
      'chapitre',
      'aleatoire',
      'staircase',
    ])
    .optional()
    .catch(undefined),
  matiere: z
    .enum(['mathematiques', 'physique-chimie'])
    .optional()
    .catch(undefined),
  chapitre: z.string().optional().catch(undefined),
})

export const Route = createFileRoute('/_authenticated/_etudiant/quiz/nouveau')({
  validateSearch: searchSchema,
  component: NouveauQuiz,
})
