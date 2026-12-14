import { createFileRoute } from '@tanstack/react-router'
import { AuthenticatedLayout } from '@/components/layout/authenticated-layout'
import { ValidationLayout } from '@/features/validation/layout'

export const Route = createFileRoute('/_authenticated/validation')({
  component: () => (
    <AuthenticatedLayout>
      <ValidationLayout />
    </AuthenticatedLayout>
  ),
})
