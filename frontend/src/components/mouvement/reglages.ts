import { createContext } from 'react'
import { type Transition, type Variants } from 'motion/react'

/** Durations in seconds (DESIGN.md: 150–250 ms micro, 300–450 ms phase). */
export const DUREE = { micro: 0.18, phase: 0.36, sortie: 0.15 } as const

/** Soft ease-out used by every Sillage entrance. */
export const EASE_SILLAGE = [0.22, 1, 0.36, 1] as const

/** Damped spring with no visible overshoot (nav indicators, layout moves). */
export const RESSORT: Transition = {
  type: 'spring',
  stiffness: 420,
  damping: 40,
  mass: 0.9,
}

/** Default delay between cascading children, in seconds (40–60 ms). */
export const PAS_CASCADE = 0.05

/** Fade + 8 px rise; `custom` is an optional delay in seconds. */
export const variantesApparition: Variants = {
  cache: { opacity: 0, y: 8 },
  visible: (delai?: number) => ({
    opacity: 1,
    y: 0,
    transition: {
      duration: DUREE.phase,
      ease: EASE_SILLAGE,
      ...(delai ? { delay: delai } : {}),
    },
  }),
}

/** True inside a <Cascade>: <Apparition> then follows the parent stagger. */
export const CascadeContexte = createContext(false)

/** Elements <Apparition> and <Cascade> can render as. */
export type BaliseMouvement =
  | 'div'
  | 'section'
  | 'article'
  | 'header'
  | 'footer'
  | 'ul'
  | 'ol'
  | 'li'
  | 'p'
  | 'span'
