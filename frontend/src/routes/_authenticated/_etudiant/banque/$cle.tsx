import { createFileRoute } from '@tanstack/react-router'
import { QuestionBanque } from '@/features/banque/question'

export const Route = createFileRoute('/_authenticated/_etudiant/banque/$cle')({
  component: QuestionBanque,
})
