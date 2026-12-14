import {
  BarChart3,
  BookOpenText,
  Bot,
  ClipboardCheck,
  Flag,
  LayoutDashboard,
  ListChecks,
  PlayCircle,
  ScrollText,
} from 'lucide-react'
import { type NavGroup } from '../types'

export const navEtudiant: NavGroup = {
  title: 'Espace élève',
  items: [
    { title: 'Accueil', url: '/', icon: LayoutDashboard },
    { title: 'Entraînement libre', url: '/quiz/nouveau', icon: PlayCircle },
    { title: 'Banque de questions', url: '/banque', icon: BookOpenText },
  ],
}

export const navValidation: NavGroup = {
  title: 'Validation',
  items: [
    { title: 'File de validation', url: '/validation', icon: ListChecks },
    {
      title: "Registre d'erreurs",
      url: '/validation/registre',
      icon: ScrollText,
    },
    { title: 'Audit', url: '/validation/audit', icon: ClipboardCheck },
    { title: 'Signalements', url: '/validation/signalements', icon: Flag },
    { title: 'Décisions IA', url: '/validation/decisions-ia', icon: Bot },
    { title: 'Statistiques', url: '/validation/statistiques', icon: BarChart3 },
  ],
}
