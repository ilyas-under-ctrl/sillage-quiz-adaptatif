import { createFileRoute } from '@tanstack/react-router'
import { filtresFileSchema } from '@/features/validation/api'
import { DetailValidation } from '@/features/validation/detail'

export const Route = createFileRoute('/_authenticated/validation/$cle')({
  validateSearch: filtresFileSchema,
  component: DetailValidation,
})
