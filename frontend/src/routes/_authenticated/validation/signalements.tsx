import { createFileRoute } from '@tanstack/react-router'
import { Signalements } from '@/features/validation/journaux'

export const Route = createFileRoute('/_authenticated/validation/signalements')(
  {
    component: Signalements,
  }
)
