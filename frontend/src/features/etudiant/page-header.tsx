import { Link, type LinkProps } from '@tanstack/react-router'
import { ArrowLeft } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Apparition } from '@/components/mouvement/apparition'

type PageHeaderProps = {
  titre: string
  children?: React.ReactNode
  /** Back link (phone-friendly arrow). */
  retour?: LinkProps & { libelle?: string }
}

/** Page title row of the student app (the shell owns the sticky top bar). */
export function PageHeader({ titre, children, retour }: PageHeaderProps) {
  const { libelle, ...lien } = retour ?? {}
  return (
    <Apparition className='flex min-h-12 items-center gap-2 px-4 pt-5'>
      {retour && (
        <Button asChild variant='ghost' size='icon' className='-ms-2 shrink-0'>
          <Link {...(lien as LinkProps)} aria-label={libelle ?? 'Retour'}>
            <ArrowLeft aria-hidden />
          </Link>
        </Button>
      )}
      <h1 className='min-w-0 flex-1 truncate font-manrope text-xl font-bold tracking-tight md:text-2xl'>
        {titre}
      </h1>
      {children && (
        <div className='flex shrink-0 items-center gap-2'>{children}</div>
      )}
    </Apparition>
  )
}
