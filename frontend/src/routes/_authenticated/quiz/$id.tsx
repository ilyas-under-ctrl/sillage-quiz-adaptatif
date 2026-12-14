import { createFileRoute } from '@tanstack/react-router'
import { LecteurQuiz } from '@/features/quiz/lecteur'

export const Route = createFileRoute('/_authenticated/quiz/$id')({
  component: LecteurQuiz,
})
