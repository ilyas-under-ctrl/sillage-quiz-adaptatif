import {
  AnimatePresence,
  motion,
  useIsPresent,
  useReducedMotion,
} from 'motion/react'
import { DUREE, EASE_SILLAGE } from './reglages'

type TransitionPhaseProps = {
  /** Identity of the current phase; changing it swaps the content. */
  phase: string | number
  children: React.ReactNode
  className?: string
  /** Called once the old phase has left. */
  onSortieTerminee?: () => void
  /**
   * `wait` (default): the old phase leaves, then the new one comes in.
   * `popLayout`: both cross-fade at once, the leaving phase taken out of the
   * flow (the parent must be positioned, e.g. `relative`).
   */
  mode?: 'wait' | 'popLayout'
}

/** Swaps content between phases (question → correction): the old one fades out, the new one rises in. */
export function TransitionPhase({
  phase,
  children,
  className,
  onSortieTerminee,
  mode = 'wait',
}: TransitionPhaseProps) {
  const reduit = useReducedMotion() === true
  return (
    <AnimatePresence
      mode={mode}
      initial={false}
      onExitComplete={onSortieTerminee}
    >
      <Phase key={phase} className={className} reduit={reduit}>
        {children}
      </Phase>
    </AnimatePresence>
  )
}

/** One phase; while it leaves it is inert, so a click can no longer change it. */
function Phase({
  className,
  reduit,
  children,
  ref,
}: {
  className?: string
  reduit: boolean
  children: React.ReactNode
  ref?: React.Ref<HTMLDivElement>
}) {
  const present = useIsPresent()
  return (
    <motion.div
      ref={ref}
      className={className}
      inert={!present}
      initial={{ opacity: 0, y: 12 }}
      animate={{
        opacity: 1,
        y: 0,
        transition: { duration: reduit ? 0 : DUREE.phase, ease: EASE_SILLAGE },
      }}
      exit={{
        opacity: 0,
        y: -6,
        transition: { duration: reduit ? 0 : DUREE.sortie, ease: 'easeIn' },
      }}
    >
      {children}
    </motion.div>
  )
}
