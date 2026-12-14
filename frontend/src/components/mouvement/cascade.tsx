import { type HTMLMotionProps, motion } from 'motion/react'
import { type BaliseMouvement, CascadeContexte, PAS_CASCADE } from './reglages'

type CascadeProps = Omit<
  HTMLMotionProps<'div'>,
  'initial' | 'animate' | 'variants'
> & {
  /** Element to render (default `div`; use `ul`/`ol` with <Apparition as='li'>). */
  as?: BaliseMouvement
  /** Delay between children in seconds (default 0.05). */
  pas?: number
  /** Delay before the first child, in seconds. */
  delai?: number
}

/** Staggers its direct <Apparition> children in (40–60 ms apart); renders one element, no extra wrappers. */
export function Cascade({
  as = 'div',
  pas = PAS_CASCADE,
  delai = 0,
  ...props
}: CascadeProps) {
  const Composant = motion[as] as typeof motion.div
  return (
    <CascadeContexte.Provider value>
      <Composant
        initial='cache'
        animate='visible'
        variants={{
          cache: {},
          visible: {
            transition: { staggerChildren: pas, delayChildren: delai },
          },
        }}
        {...props}
      />
    </CascadeContexte.Provider>
  )
}
