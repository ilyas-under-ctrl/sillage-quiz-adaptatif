import { createFileRoute } from '@tanstack/react-router'
import { Statistiques } from '@/features/validation/statistiques'

export const Route = createFileRoute('/_authenticated/validation/statistiques')(
  {
    component: Statistiques,
  }
)
