import { Star } from 'lucide-react'
import { motion } from 'motion/react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { useBasculerFavori } from './api'

/** Star toggle for a bank question (POST / DELETE /api/favoris/). */
export function BoutonFavori({
  cle,
  favori,
  className,
}: {
  cle: string
  favori: boolean
  className?: string
}) {
  const basculer = useBasculerFavori()
  const actif =
    basculer.isPending && basculer.variables?.cle === cle
      ? basculer.variables.favori
      : favori
  return (
    <Button
      type='button'
      variant='ghost'
      size='icon'
      className={cn('shrink-0', className)}
      aria-pressed={actif}
      aria-label={actif ? 'Retirer des favoris' : 'Ajouter aux favoris'}
      title={actif ? 'Retirer des favoris' : 'Ajouter aux favoris'}
      disabled={basculer.isPending}
      onClick={() => basculer.mutate({ cle, favori: !actif })}
    >
      <motion.span
        className='grid place-items-center'
        initial={false}
        animate={actif ? { scale: [1, 1.28, 1] } : { scale: 1 }}
        transition={{ duration: 0.32, ease: 'easeOut' }}
      >
        <Star
          className={cn(
            'size-5 transition-colors duration-150',
            actif ? 'fill-primary/20 text-primary' : 'text-muted-foreground'
          )}
          aria-hidden
        />
      </motion.span>
    </Button>
  )
}
