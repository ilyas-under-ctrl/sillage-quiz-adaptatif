import { incertitude, libelleNiveau, niveau } from '@/lib/libelles'
import { cn } from '@/lib/utils'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import { BarreAnimee } from './barre'

/** θ shown as "62 / 100 · Avancé ± 9". */
export function NiveauLisible({
  theta,
  se,
  taille = 'grand',
}: {
  theta: number
  se?: number | null
  taille?: 'grand' | 'petit'
}) {
  const points = niveau(theta)
  return (
    <div>
      <div className='flex flex-wrap items-baseline gap-x-2'>
        <NombreAnime
          value={points}
          className={cn(
            'font-manrope font-bold tracking-tight',
            taille === 'grand' ? 'text-4xl' : 'text-xl'
          )}
        />
        <span className='text-sm text-muted-foreground'>/ 100</span>
        <span className='ms-1 text-sm font-medium'>
          {libelleNiveau(points)}
        </span>
      </div>
      {se != null && (
        <div className='mt-1 text-xs text-muted-foreground tabular-nums'>
          Incertitude ± {incertitude(se)} points · θ ={' '}
          {theta.toFixed(2).replace('.', ',')}
        </div>
      )}
      <BarreNiveau valeur={points} className='mt-2' />
    </div>
  )
}

export function BarreNiveau({
  valeur,
  className,
}: {
  valeur: number
  className?: string
}) {
  return (
    <div
      className={cn('w-full', className)}
      role='meter'
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={valeur}
      aria-label='Niveau sur 100'
    >
      <BarreAnimee valeur={valeur / 100} className='h-1.5' />
    </div>
  )
}
