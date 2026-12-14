import { createFileRoute } from '@tanstack/react-router'
import { DecisionsIA } from '@/features/validation/journaux'

export const Route = createFileRoute('/_authenticated/validation/decisions-ia')(
  {
    component: DecisionsIA,
  }
)
