import { createFileRoute } from '@tanstack/react-router'
import { EspaceEtudiant } from '@/features/etudiant/shell'

export const Route = createFileRoute('/_authenticated/_etudiant')({
  component: EspaceEtudiant,
})
