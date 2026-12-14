import { motion } from 'motion/react'
import { cn } from '@/lib/utils'
import { EASE_SILLAGE } from '@/components/mouvement/reglages'

/** Clamps a ratio to 0–1 (NaN and Infinity become 0). */
function ratio(v: number): number {
  return Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : 0
}

/**
 * Thin bar whose fill grows from the left (scaleX) to `valeur` (0–1).
 * Decorative by default: give the track a role/label where it carries meaning.
 */
export function BarreAnimee({
  valeur,
  couleur = 'bg-primary',
  delai = 0,
  className,
}: {
  /** 0–1, clamped. */
  valeur: number
  /** Fill colour class (default `bg-primary`). */
  couleur?: string
  /** Seconds before the fill starts. */
  delai?: number
  /** Track classes; height defaults to h-2. */
  className?: string
}) {
  return (
    <span
      className={cn(
        'block h-2 w-full overflow-hidden rounded-full bg-muted',
        className
      )}
    >
      <motion.span
        className={cn('block h-full origin-left rounded-full', couleur)}
        initial={{ scaleX: 0 }}
        animate={{ scaleX: ratio(valeur) }}
        transition={{ duration: 0.7, ease: EASE_SILLAGE, delay: delai }}
      />
    </span>
  )
}
