import { AlertTriangle, RotateCw } from 'lucide-react'
import { messageErreur } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'

/** Loading placeholder: a few skeleton lines. */
export function Chargement({
  lignes = 3,
  className,
}: {
  lignes?: number
  className?: string
}) {
  return (
    <div
      className={cn('space-y-3', className)}
      aria-busy='true'
      aria-live='polite'
    >
      <span className='sr-only'>Chargement…</span>
      {Array.from({ length: lignes }, (_, i) => (
        <Skeleton key={i} className={cn('h-10', i === 0 && 'h-16')} />
      ))}
    </div>
  )
}

/** Error state with the API message and a retry button. */
export function Erreur({
  erreur,
  reessayer,
  className,
}: {
  erreur: unknown
  reessayer?: () => void
  className?: string
}) {
  return (
    <div
      role='alert'
      className={cn(
        'flex flex-col items-start gap-3 rounded-md border border-destructive/40 p-4 text-sm sm:flex-row sm:items-center',
        className
      )}
    >
      <AlertTriangle className='size-4 shrink-0 text-destructive' aria-hidden />
      <span className='flex-1'>
        {messageErreur(erreur, 'Chargement impossible.')}
      </span>
      {reessayer && (
        <Button variant='outline' onClick={reessayer}>
          <RotateCw aria-hidden />
          Réessayer
        </Button>
      )}
    </div>
  )
}

/** Empty state: short title, one line, optional action. */
export function Vide({
  titre,
  children,
  action,
  icone: Icone,
  className,
}: {
  titre: string
  children?: React.ReactNode
  action?: React.ReactNode
  icone?: React.ElementType
  className?: string
}) {
  return (
    <div
      className={cn(
        'flex flex-col items-center gap-2 rounded-md border border-dashed px-4 py-10 text-center',
        className
      )}
    >
      {Icone && <Icone className='size-6 text-muted-foreground' aria-hidden />}
      <p className='font-medium'>{titre}</p>
      {children && (
        <div className='max-w-prose text-sm text-muted-foreground'>
          {children}
        </div>
      )}
      {action && <div className='mt-2'>{action}</div>}
    </div>
  )
}
