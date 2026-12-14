import { createFileRoute } from '@tanstack/react-router'
import { filtresFileSchema } from '@/features/validation/api'
import { FileValidation } from '@/features/validation/file'

export const Route = createFileRoute('/_authenticated/validation/')({
  validateSearch: filtresFileSchema,
  component: FileValidation,
})
