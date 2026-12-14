import {
  Award,
  BadgeCheck,
  BookCheck,
  BookOpen,
  BookOpenCheck,
  Brain,
  CalendarCheck,
  CircleCheckBig,
  Crown,
  Flame,
  FlameKindling,
  Footprints,
  GraduationCap,
  ListChecks,
  Medal,
  Sparkles,
  Star,
  Target,
  Timer,
  Trophy,
  Zap,
} from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { cn } from '@/lib/utils'
import { EASE_SILLAGE } from '@/components/mouvement/reglages'

/** Circular progress ring (SVG), content centred inside. */
export function Anneau({
  valeur,
  taille = 40,
  epaisseur = 4,
  couleur = 'text-primary',
  label,
  children,
  className,
}: {
  /** 0–1 */
  valeur: number
  taille?: number
  epaisseur?: number
  couleur?: string
  label?: string
  children?: React.ReactNode
  className?: string
}) {
  const r = (taille - epaisseur) / 2
  const c = 2 * Math.PI * r
  const p = Math.min(1, Math.max(0, Number.isFinite(valeur) ? valeur : 0))
  const reduit = useReducedMotion()
  return (
    <div
      className={cn(
        'relative inline-grid shrink-0 place-items-center',
        className
      )}
      style={{ width: taille, height: taille }}
      role={label ? 'img' : undefined}
      aria-label={label}
    >
      <svg
        width={taille}
        height={taille}
        viewBox={`0 0 ${taille} ${taille}`}
        className='-rotate-90'
        aria-hidden
      >
        <circle
          cx={taille / 2}
          cy={taille / 2}
          r={r}
          fill='none'
          stroke='currentColor'
          strokeWidth={epaisseur}
          className='text-muted'
        />
        {p > 0 && (
          <motion.circle
            cx={taille / 2}
            cy={taille / 2}
            r={r}
            fill='none'
            stroke='currentColor'
            strokeWidth={epaisseur}
            strokeLinecap='round'
            strokeDasharray={c}
            initial={reduit ? false : { strokeDashoffset: c }}
            animate={{ strokeDashoffset: c * (1 - p) }}
            transition={{ duration: reduit ? 0 : 0.7, ease: EASE_SILLAGE }}
            className={couleur}
          />
        )}
      </svg>
      {children && (
        <div
          className='absolute inset-0 grid place-items-center'
          aria-hidden={!!label}
        >
          {children}
        </div>
      )}
    </div>
  )
}

/** Mastery level 0–5 (the API's `couronnes`) as five sober segments. */
export function Paliers({
  n,
  avecTexte = false,
  className,
}: {
  n: number
  avecTexte?: boolean
  className?: string
}) {
  return (
    <span
      className={cn('inline-flex items-center gap-2', className)}
      role='img'
      aria-label={`Niveau ${n} sur 5`}
    >
      <span className='flex gap-0.5' aria-hidden>
        {Array.from({ length: 5 }, (_, i) => (
          <span
            key={i}
            className={cn(
              'h-1.5 w-3 rounded-full',
              i < n ? 'bg-primary' : 'bg-muted-foreground/25'
            )}
          />
        ))}
      </span>
      {avecTexte && (
        <span
          className='text-xs text-muted-foreground tabular-nums'
          aria-hidden
        >
          Niveau {n}/5
        </span>
      )}
    </span>
  )
}

/** Streak flame: accent when today is done, muted otherwise. */
export function Flamme({
  actif,
  className,
}: {
  actif: boolean
  className?: string
}) {
  return (
    <Flame
      aria-hidden
      className={cn(
        actif ? 'fill-primary/20 text-primary' : 'text-muted-foreground',
        className
      )}
    />
  )
}

const ICONES: Record<string, React.ElementType> = {
  award: Award,
  'badge-check': BadgeCheck,
  'book-check': BookCheck,
  'book-open': BookOpen,
  'book-open-check': BookOpenCheck,
  'flame-kindling': FlameKindling,
  'list-checks': ListChecks,
  brain: Brain,
  'calendar-check': CalendarCheck,
  'circle-check': CircleCheckBig,
  'check-circle': CircleCheckBig,
  crown: Crown,
  flame: Flame,
  footprints: Footprints,
  'graduation-cap': GraduationCap,
  medal: Medal,
  sparkles: Sparkles,
  star: Star,
  target: Target,
  timer: Timer,
  trophy: Trophy,
  zap: Zap,
}

/** Lucide icon by name (badges); unknown names fall back to a medal. */
export function IconeBadge({
  nom,
  className,
}: {
  nom: string
  className?: string
}) {
  const Icone = ICONES[nom] ?? Award
  return <Icone aria-hidden className={className} />
}

/** Quiet "+15 XP" indicator. */
export function PuceXp({ xp, className }: { xp: number; className?: string }) {
  return (
    <span
      className={cn(
        'text-sm font-medium text-muted-foreground tabular-nums',
        className
      )}
    >
      +{xp} XP
    </span>
  )
}

/** Card-like section with an optional heading. */
export function Section({
  titre,
  action,
  children,
  className,
  id,
}: {
  titre?: React.ReactNode
  action?: React.ReactNode
  children: React.ReactNode
  className?: string
  id?: string
}) {
  return (
    <section
      aria-labelledby={titre && id ? id : undefined}
      className={cn('rounded-xl border bg-card p-4', className)}
    >
      {(titre || action) && (
        <div className='mb-3 flex min-h-8 items-center justify-between gap-2'>
          {titre && (
            <h2 id={id} className='text-sm font-semibold'>
              {titre}
            </h2>
          )}
          {action}
        </div>
      )}
      {children}
    </section>
  )
}
