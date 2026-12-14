import { ThemeSwitch } from '@/components/theme-switch'
import { Header } from './header'

type PageHeaderProps = {
  titre: string
  children?: React.ReactNode
}

/** Sticky page header: sidebar toggle, page title, optional actions, theme switch. */
export function PageHeader({ titre, children }: PageHeaderProps) {
  return (
    <Header fixed>
      <h1 className='truncate text-base font-semibold'>{titre}</h1>
      <div className='ms-auto flex items-center gap-2'>
        {children}
        <ThemeSwitch />
      </div>
    </Header>
  )
}
