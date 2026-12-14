import { MotionConfig } from 'motion/react'

/** App-wide motion settings: honours the OS reduced-motion setting (fades only). */
export function MouvementConfig({ children }: { children: React.ReactNode }) {
  return <MotionConfig reducedMotion='user'>{children}</MotionConfig>
}
