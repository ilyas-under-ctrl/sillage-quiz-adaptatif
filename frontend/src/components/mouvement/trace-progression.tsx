import { useEffect, useId, useLayoutEffect, useRef } from 'react'
import {
  animate,
  motion,
  useMotionValue,
  useMotionValueEvent,
  useReducedMotion,
} from 'motion/react'
import { cn } from '@/lib/utils'
import { EASE_SILLAGE } from './reglages'

/** The brand wake: a gentle curve across a 240 × 28 box. */
const CHEMIN = 'M8 18 C 48 6, 88 26, 128 15 S 200 6, 232 13'

type TraceProgressionProps = {
  value: number
  max: number
  /** Accessible name of the progress bar (default "Progression"). */
  label?: string
  /** Readable value for screen readers, e.g. "Question 3 sur 10". */
  valueText?: string
  /** Sizes the trail; its height follows the width (aspect 240:28). */
  className?: string
}

/** Progress drawn as the Sillage wake: the curve fills to `value / max`, the dot rides its head. */
export function TraceProgression({
  value,
  max,
  label = 'Progression',
  valueText,
  className,
}: TraceProgressionProps) {
  const ratio = max > 0 ? Math.min(Math.max(value / max, 0), 1) : 0
  const reduit = useReducedMotion()
  const progres = useMotionValue(reduit ? ratio : 0)
  const piste = useRef<SVGPathElement>(null)
  const tete = useRef<SVGCircleElement>(null)
  const degrade = useRef<SVGLinearGradientElement>(null)
  const id = `trace-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`

  // One motion value drives the drawn length, the dot and the fade behind it.
  const placerTete = (p: number) => {
    const chemin = piste.current
    if (!chemin) return
    const point = chemin.getPointAtLength(p * chemin.getTotalLength())
    tete.current?.setAttribute('cx', String(point.x))
    tete.current?.setAttribute('cy', String(point.y))
    degrade.current?.setAttribute('x2', String(Math.max(point.x, 9)))
  }

  useLayoutEffect(() => placerTete(progres.get()))
  useMotionValueEvent(progres, 'change', placerTete)

  useEffect(() => {
    if (reduit) {
      progres.set(ratio)
      return
    }
    const controle = animate(progres, ratio, {
      duration: 0.6,
      ease: EASE_SILLAGE,
    })
    return () => controle.stop()
  }, [ratio, reduit, progres])

  return (
    <div
      role='progressbar'
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={Math.max(max, 0)}
      aria-valuenow={Math.min(Math.max(value, 0), Math.max(max, 0))}
      aria-valuetext={valueText}
      className={cn('text-primary', className)}
    >
      <svg
        viewBox='0 0 240 28'
        className='block h-auto w-full overflow-visible'
        aria-hidden
        focusable='false'
      >
        <defs>
          <linearGradient
            ref={degrade}
            id={id}
            gradientUnits='userSpaceOnUse'
            x1='8'
            x2='232'
            y1='0'
            y2='0'
          >
            <stop offset='0' stopColor='currentColor' stopOpacity='0.35' />
            <stop offset='1' stopColor='currentColor' stopOpacity='1' />
          </linearGradient>
        </defs>
        <path
          ref={piste}
          d={CHEMIN}
          fill='none'
          stroke='var(--border)'
          strokeWidth='3'
          strokeLinecap='round'
        />
        <motion.path
          d={CHEMIN}
          fill='none'
          stroke={`url(#${id})`}
          strokeWidth='3.5'
          strokeLinecap='round'
          style={{ pathLength: progres }}
        />
        <circle
          ref={tete}
          cx='8'
          cy='18'
          r='5.5'
          fill='currentColor'
          stroke='var(--background)'
          strokeWidth='2.5'
        />
      </svg>
    </div>
  )
}
