import { useEffect, useLayoutEffect, useRef } from 'react'
import {
  animate,
  useMotionValue,
  useMotionValueEvent,
  useReducedMotion,
} from 'motion/react'
import { cn } from '@/lib/utils'
import { EASE_SILLAGE } from './reglages'

const formatParDefaut = new Intl.NumberFormat('fr-FR').format

type NombreAnimeProps = {
  value: number
  /** Formats the rounded number, e.g. (n) => n + ' %'. Default: fr-FR grouping. */
  format?: (n: number) => string
  /** Decimals kept while counting (default 0). */
  decimales?: number
  /** Starting value on first render (default 0). */
  depuis?: number
  /** Count duration in seconds (default 0.8). */
  duree?: number
  /** False holds the visible count at `depuis` (the screen-reader text keeps the final value); the count starts when it turns true. Default true. */
  actif?: boolean
  className?: string
}

/** Counts to `value` with tabular numbers; screen readers only get the final value. */
export function NombreAnime({
  value,
  format = formatParDefaut,
  decimales = 0,
  depuis = 0,
  duree = 0.8,
  actif = true,
  className,
}: NombreAnimeProps) {
  const reduit = useReducedMotion()
  const affiche = useRef<HTMLSpanElement>(null)
  const valeur = useMotionValue(reduit ? value : depuis)
  const formater = useRef((n: number) => format(n))

  // Keep the formatter current and paint the visible text before first paint.
  useLayoutEffect(() => {
    const facteur = 10 ** decimales
    formater.current = (n) => format(Math.round(n * facteur) / facteur)
    if (affiche.current)
      affiche.current.textContent = formater.current(valeur.get())
  })

  useMotionValueEvent(valeur, 'change', (n) => {
    if (affiche.current) affiche.current.textContent = formater.current(n)
  })

  useEffect(() => {
    if (reduit) {
      valeur.set(value)
      return
    }
    if (!actif) return
    const controle = animate(valeur, value, {
      duration: duree,
      ease: EASE_SILLAGE,
    })
    return () => controle.stop()
  }, [value, reduit, duree, valeur, actif])

  return (
    <span className={cn('tabular-nums', className)}>
      <span ref={affiche} aria-hidden />
      <span className='sr-only'>{format(value)}</span>
    </span>
  )
}
