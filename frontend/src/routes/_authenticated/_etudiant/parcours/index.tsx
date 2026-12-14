import { createFileRoute, redirect } from '@tanstack/react-router'

export const Route = createFileRoute('/_authenticated/_etudiant/parcours/')({
  beforeLoad: () => {
    throw redirect({
      to: '/parcours/$matiere',
      params: { matiere: 'mathematiques' },
      replace: true,
    })
  },
})
