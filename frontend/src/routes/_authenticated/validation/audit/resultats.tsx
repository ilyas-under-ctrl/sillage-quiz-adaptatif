import { createFileRoute } from '@tanstack/react-router'
import { ResultatsAuditPage } from '@/features/validation/audit-resultats'

export const Route = createFileRoute(
  '/_authenticated/validation/audit/resultats'
)({
  component: ResultatsAuditPage,
})
