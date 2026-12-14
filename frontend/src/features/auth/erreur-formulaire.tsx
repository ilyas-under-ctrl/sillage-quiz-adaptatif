import { CircleAlert } from 'lucide-react'
import { Apparition } from '@/components/mouvement/apparition'

/** Form-level error under the fields: terracotta surface + icon, eases in on each new message. */
export function ErreurFormulaire({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <Apparition
      key={message}
      role='alert'
      className='flex items-start gap-2.5 rounded-lg border border-faux/40 bg-faux-surface px-3.5 py-3 text-sm text-pretty text-faux-texte'
    >
      <CircleAlert className='mt-0.5 size-4 shrink-0' aria-hidden />
      <span>{message}</span>
    </Apparition>
  )
}
