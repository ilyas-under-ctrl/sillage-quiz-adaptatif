import { useId } from 'react'
import { motion } from 'motion/react'
import { MARQUE_NOM } from '@/lib/app'
import { cn } from '@/lib/utils'

type LogoSillageProps = {
  /** `mark`: the dot and its wake; `full`: mark + "Sillage" wordmark. */
  variant?: 'mark' | 'full'
  className?: string
  /** Mark colour (default `text-primary`; `text-foreground` for the validator). */
  classNameMarque?: string
  /** Draws the wake out of the dot on mount (auth pages, splash). */
  anime?: boolean
  /** Accessible name when the mark stands alone and is not decorative. */
  titre?: string
}

/** The Sillage logo: a dot (the student) and a curved wake that widens and fades behind it. */
export function LogoSillage({
  variant = 'mark',
  className,
  classNameMarque,
  anime = false,
  titre,
}: LogoSillageProps) {
  const id = `sillage-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`
  const seul = variant === 'mark'
  const marque = (
    <svg
      viewBox='0 0 32 32'
      className={cn(
        'shrink-0 text-primary',
        seul ? cn('size-6', className) : 'size-[1.6em]',
        classNameMarque
      )}
      role={seul && titre ? 'img' : undefined}
      aria-label={seul ? titre : undefined}
      aria-hidden={seul && titre ? undefined : true}
      focusable='false'
    >
      <defs>
        <linearGradient
          id={id}
          gradientUnits='userSpaceOnUse'
          x1='22'
          y1='11'
          x2='3'
          y2='27'
        >
          <stop offset='0' stopColor='currentColor' stopOpacity='0.9' />
          <stop offset='1' stopColor='currentColor' stopOpacity='0.06' />
        </linearGradient>
      </defs>
      <motion.path
        d='M19.4 11.2 C 13.6 13.4 7.4 17.2 2.4 23.2 L 5.8 28.6 C 10.4 21.4 15.6 16.6 21.6 13.8 Z'
        fill={`url(#${id})`}
        style={{ originX: 1, originY: 0 }}
        initial={anime ? { opacity: 0, scale: 0.4 } : false}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.6, delay: 0.12, ease: [0.22, 1, 0.36, 1] }}
      />
      <circle cx='24' cy='9.5' r='5' fill='currentColor' />
    </svg>
  )
  if (seul) return marque
  return (
    <span
      className={cn(
        'inline-flex items-center gap-2 font-manrope font-bold tracking-tight',
        className
      )}
    >
      {marque}
      <span>{MARQUE_NOM}</span>
    </span>
  )
}
