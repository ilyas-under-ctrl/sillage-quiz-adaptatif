import { useContext } from 'react'
import { type HTMLMotionProps, motion } from 'motion/react'
import {
  type BaliseMouvement,
  CascadeContexte,
  PAS_CASCADE,
  variantesApparition,
} from './reglages'

type ApparitionProps = Omit<
  HTMLMotionProps<'div'>,
  'initial' | 'animate' | 'variants' | 'custom'
> & {
  /** Element to render (default `div`). */
  as?: BaliseMouvement
  /** Extra delay in seconds. */
  delai?: number
  /** Position in a hand-made stagger: adds `index × 50 ms` of delay. */
  index?: number
}

/** Fades content in with an 8 px rise; inside <Cascade> it follows the stagger. */
export function Apparition({
  as = 'div',
  delai = 0,
  index,
  ...props
}: ApparitionProps) {
  const dansCascade = useContext(CascadeContexte)
  const Composant = motion[as] as typeof motion.div
  if (dansCascade && index === undefined && delai === 0)
    return <Composant variants={variantesApparition} {...props} />
  return (
    <Composant
      initial='cache'
      animate='visible'
      variants={variantesApparition}
      custom={delai + (index ?? 0) * PAS_CASCADE}
      {...props}
    />
  )
}
