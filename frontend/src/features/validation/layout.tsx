import { Link, Outlet } from '@tanstack/react-router'
import { ShieldAlert } from 'lucide-react'
import { useMoi } from '@/hooks/use-moi'
import { Button } from '@/components/ui/button'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { navValidation } from '@/components/layout/data/navigation'
import { Main } from '@/components/layout/main'
import { PageHeader } from '@/components/layout/page-header'

/** Validator workspace: access guard + section tabs. */
export function ValidationLayout() {
  const moi = useMoi()

  if (moi.isPending)
    return (
      <>
        <PageHeader titre='Validation' />
        <Main>
          <Chargement />
        </Main>
      </>
    )
  if (moi.isError)
    return (
      <>
        <PageHeader titre='Validation' />
        <Main>
          <Erreur erreur={moi.error} reessayer={() => moi.refetch()} />
        </Main>
      </>
    )
  if (!moi.data.peut_valider)
    return (
      <>
        <PageHeader titre='Validation' />
        <Main>
          <Vide
            icone={ShieldAlert}
            titre='Accès réservé aux validateurs'
            action={
              <Button asChild variant='outline'>
                <Link to='/'>Tableau de bord</Link>
              </Button>
            }
          >
            Ton compte n'a pas le rôle de validateur.
          </Vide>
        </Main>
      </>
    )

  return (
    <>
      <PageHeader titre='Validation' />
      <nav
        aria-label='Sections de la validation'
        className='no-scrollbar flex gap-1 overflow-x-auto border-b px-4'
      >
        {navValidation.items.map((item) => (
          <Link
            key={item.title}
            to={item.url as string}
            activeOptions={{
              exact: item.url === '/validation',
              includeSearch: false,
            }}
            className='flex h-10 shrink-0 items-center border-b-2 border-transparent px-3 text-sm whitespace-nowrap text-muted-foreground hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none data-[status=active]:border-primary data-[status=active]:font-medium data-[status=active]:text-foreground'
          >
            {item.title}
          </Link>
        ))}
      </nav>
      <Outlet />
    </>
  )
}
