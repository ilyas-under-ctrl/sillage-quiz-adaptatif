import { createFileRoute } from '@tanstack/react-router'
import { Audit } from '@/features/validation/audit'

export const Route = createFileRoute('/_authenticated/validation/audit/')({
  component: Audit,
})
