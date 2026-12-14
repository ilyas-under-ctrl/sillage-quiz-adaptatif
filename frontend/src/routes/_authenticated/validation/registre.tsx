import { createFileRoute } from '@tanstack/react-router'
import { Registre } from '@/features/validation/journaux'

export const Route = createFileRoute('/_authenticated/validation/registre')({
  component: Registre,
})
