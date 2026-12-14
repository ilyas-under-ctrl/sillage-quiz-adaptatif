import { Link, Navigate, Outlet } from '@tanstack/react-router'
import {
  ChartLine,
  Check,
  House,
  Library,
  LogOut,
  Map as IconeCarte,
  RotateCcw,
  ShieldCheck,
  Target,
  Timer,
  Trophy,
  UserRound,
} from 'lucide-react'
import { LayoutGroup, motion } from 'motion/react'
import { MARQUE_NOM, MARQUE_SIGNATURE } from '@/lib/app'
import { cn } from '@/lib/utils'
import useDialogState from '@/hooks/use-dialog-state'
import { useMoi } from '@/hooks/use-moi'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Skeleton } from '@/components/ui/skeleton'
import { LogoSillage } from '@/components/marque/logo'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import { RESSORT } from '@/components/mouvement/reglages'
import { SignOutDialog } from '@/components/sign-out-dialog'
import { SkipToMain } from '@/components/skip-to-main'
import { useApprenant } from './api'
import { Anneau, Flamme } from './commun'
import { useEspaceEtudiant } from './espace'
import { nombre } from './libelles'

type ItemNav = {
  titre: string
  court?: string
  url:
    | '/'
    | '/parcours'
    | '/revisions'
    | '/concours-blancs'
    | '/banque'
    | '/progres'
    | '/classement'
    | '/profil'
  icone: React.ElementType
  mobile: boolean
}

const NAV: ItemNav[] = [
  { titre: 'Accueil', url: '/', icone: House, mobile: true },
  { titre: 'Parcours', url: '/parcours', icone: IconeCarte, mobile: true },
  { titre: 'Révisions', url: '/revisions', icone: RotateCcw, mobile: true },
  {
    titre: 'Concours blancs',
    court: 'Concours',
    url: '/concours-blancs',
    icone: Timer,
    mobile: true,
  },
  { titre: 'Banque', url: '/banque', icone: Library, mobile: false },
  { titre: 'Progrès', url: '/progres', icone: ChartLine, mobile: false },
  { titre: 'Classement', url: '/classement', icone: Trophy, mobile: false },
  { titre: 'Profil', url: '/profil', icone: UserRound, mobile: true },
]

/** Student shell: left nav on desktop, bottom tab bar on phones, stats top bar. */
export function EspaceEtudiant() {
  useEspaceEtudiant()
  const apprenant = useApprenant()

  if (apprenant.data && !apprenant.data.onboarding_fait)
    return <Navigate to='/bienvenue' replace />

  return (
    <div className='min-h-svh bg-background md:grid md:grid-cols-[15rem_minmax(0,1fr)]'>
      <SkipToMain />
      <NavLaterale revisionsDues={apprenant.data?.revisions_dues ?? 0} />
      <div className='flex min-w-0 flex-col'>
        <BarreHaut />
        <div
          id='content'
          className='mx-auto w-full max-w-5xl flex-1 pb-28 md:pb-12'
        >
          <Outlet />
        </div>
      </div>
      <BarreOnglets revisionsDues={apprenant.data?.revisions_dues ?? 0} />
    </div>
  )
}

const classeLienNav =
  'pression relative isolate flex min-h-11 items-center gap-3 rounded-lg px-3 text-sm font-medium text-muted-foreground hover:bg-accent hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none data-[status=active]:text-primary data-[status=active]:hover:bg-transparent'

/** Active-item highlight that slides between nav items (shared layoutId). */
function IndicateurActif({ id, className }: { id: string; className: string }) {
  return (
    <motion.span
      layoutId={id}
      transition={RESSORT}
      className={cn('absolute -z-10 bg-primary/10', className)}
      aria-hidden
    />
  )
}

function NavLaterale({ revisionsDues }: { revisionsDues: number }) {
  const { data: moi } = useMoi()
  return (
    <motion.aside
      layoutRoot
      className='sticky top-0 h-svh border-e max-md:hidden'
    >
      <nav
        aria-label='Navigation principale'
        className='flex h-full flex-col gap-1 p-3'
      >
        <Link
          to='/'
          aria-label={`${MARQUE_NOM}, accueil`}
          className='mb-4 flex min-h-14 flex-col justify-center gap-0.5 rounded-lg px-3 focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none'
        >
          <LogoSillage variant='full' className='text-lg text-foreground' />
          <span className='ps-[2.15rem] text-xs font-medium text-muted-foreground'>
            {MARQUE_SIGNATURE}
          </span>
        </Link>
        <LayoutGroup id='nav-laterale'>
          {NAV.map((item) => (
            <Link
              key={item.url}
              to={item.url}
              activeOptions={{ exact: item.url === '/', includeSearch: false }}
              className={classeLienNav}
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <IndicateurActif
                      id='nav-laterale-actif'
                      className='inset-0 rounded-lg'
                    />
                  )}
                  <item.icone className='size-5 shrink-0' aria-hidden />
                  <span className='flex-1 truncate'>{item.titre}</span>
                  {item.url === '/revisions' && revisionsDues > 0 && (
                    <span className='rounded-full bg-primary/10 px-2 py-0.5 text-xs font-semibold text-primary tabular-nums'>
                      {revisionsDues}
                      <span className='sr-only'> à revoir</span>
                    </span>
                  )}
                </>
              )}
            </Link>
          ))}
        </LayoutGroup>
        {moi?.peut_valider && (
          <Link to='/validation' className={cn(classeLienNav, 'mt-auto')}>
            <ShieldCheck className='size-5 shrink-0' aria-hidden />
            Espace validation
          </Link>
        )}
      </nav>
    </motion.aside>
  )
}

function BarreOnglets({ revisionsDues }: { revisionsDues: number }) {
  return (
    <motion.nav
      layoutRoot
      aria-label='Navigation principale'
      className='fixed inset-x-0 bottom-0 z-40 border-t bg-background pb-[env(safe-area-inset-bottom)] md:hidden'
    >
      <LayoutGroup id='onglets'>
        <ul className='grid grid-cols-5'>
          {NAV.filter((i) => i.mobile).map((item) => (
            <li key={item.url}>
              <Link
                to={item.url}
                activeOptions={{
                  exact: item.url === '/',
                  includeSearch: false,
                }}
                className='relative flex min-h-16 pression flex-col items-center justify-center gap-1 px-1 text-[11px] font-medium text-muted-foreground focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none data-[status=active]:font-semibold data-[status=active]:text-primary'
              >
                {({ isActive }) => (
                  <>
                    <span className='relative isolate grid h-7 w-12 place-items-center'>
                      {isActive && (
                        <IndicateurActif
                          id='onglets-actif'
                          className='inset-0 rounded-full'
                        />
                      )}
                      <item.icone className='size-5' aria-hidden />
                    </span>
                    <span className='max-w-full truncate'>
                      {item.court ?? item.titre}
                    </span>
                    {item.court && (
                      <span className='sr-only'>{item.titre}</span>
                    )}
                    {item.url === '/revisions' && revisionsDues > 0 && (
                      <span className='absolute top-1.5 left-1/2 ms-2 rounded-full bg-primary/15 px-1.5 text-[10px] leading-4 font-semibold text-primary tabular-nums'>
                        {revisionsDues > 99 ? '99+' : revisionsDues}
                        <span className='sr-only'> à revoir</span>
                      </span>
                    )}
                  </>
                )}
              </Link>
            </li>
          ))}
        </ul>
      </LayoutGroup>
    </motion.nav>
  )
}

function BarreHaut() {
  return (
    <header className='sticky top-0 z-30 border-b bg-background'>
      <div className='mx-auto flex h-14 max-w-5xl items-center gap-2 px-4'>
        <Link
          to='/'
          aria-label={`${MARQUE_NOM}, accueil`}
          className='-ms-1 flex min-h-10 shrink-0 items-center gap-1.5 rounded-lg px-1 focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none md:hidden'
        >
          <LogoSillage className='size-7' />
          <span className='font-manrope text-base font-bold tracking-tight max-[400px]:hidden'>
            {MARQUE_NOM}
          </span>
        </Link>
        <div className='ms-auto flex min-w-0 items-center gap-1 sm:gap-2'>
          <StatsHaut />
          <MenuCompte />
        </div>
      </div>
    </header>
  )
}

const classePuce =
  'pression flex h-10 items-center gap-1.5 rounded-full px-2.5 text-sm font-semibold tabular-nums hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none'

function StatsHaut() {
  const { data: a, isPending, isError } = useApprenant()
  if (isPending)
    return (
      <div className='flex items-center gap-2' aria-hidden>
        <Skeleton className='h-7 w-12 rounded-full' />
        <Skeleton className='h-7 w-20 rounded-full' />
        <Skeleton className='size-8 rounded-full' />
      </div>
    )
  if (isError || !a) return null

  const serie = a.serie.actuelle
  const objectif = a.aujourdhui.objectif || a.objectif_xp_jour
  const atteint = a.aujourdhui.objectif_atteint
  return (
    <>
      <Link
        to='/progres'
        className={classePuce}
        aria-label={`Série : ${serie} jour${serie > 1 ? 's' : ''}${a.serie.aujourdhui_fait ? '' : ", pas encore d'activité aujourd'hui"}`}
        title='Série de jours'
      >
        <Flamme actif={a.serie.aujourdhui_fait} className='size-5' />
        <span
          className={cn(
            a.serie.aujourdhui_fait
              ? 'text-foreground'
              : 'text-muted-foreground'
          )}
        >
          {serie}
        </span>
      </Link>
      <Link
        to='/progres'
        className={classePuce}
        aria-label={`Niveau ${a.niveau}, ${nombre(a.xp_total)} XP au total`}
        title='Niveau et XP'
      >
        <span className='grid h-6 min-w-6 place-items-center rounded-full bg-primary/10 px-1 text-xs font-bold text-primary'>
          {a.niveau}
        </span>
        <span>
          <NombreAnime value={a.xp_total} format={nombre} />
          <span className='ms-0.5 text-xs font-medium text-muted-foreground'>
            XP
          </span>
        </span>
      </Link>
      <Link
        to='/'
        className='grid size-10 place-items-center rounded-full hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none'
        aria-label={`Objectif du jour : ${a.aujourdhui.xp} sur ${objectif} XP${atteint ? ', atteint' : ''}`}
        title='Objectif du jour'
      >
        <Anneau
          valeur={a.aujourdhui.xp / objectif}
          taille={32}
          epaisseur={4}
          couleur='text-primary'
        >
          {atteint ? (
            <Check className='size-3.5 text-primary' strokeWidth={3} />
          ) : (
            <Target className='size-3.5 text-muted-foreground' />
          )}
        </Anneau>
      </Link>
    </>
  )
}

function MenuCompte() {
  const { data: moi } = useMoi()
  const [ouvert, setOuvert] = useDialogState()
  const nom = moi?.first_name || moi?.username || ''
  const initiales = (nom || '?').slice(0, 2).toUpperCase()
  return (
    <>
      <DropdownMenu modal={false}>
        <DropdownMenuTrigger asChild>
          <button
            type='button'
            className='grid size-10 shrink-0 place-items-center rounded-full focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none'
            aria-label='Menu du compte'
          >
            <Avatar className='size-8'>
              <AvatarFallback className='bg-primary/10 text-xs font-semibold text-primary'>
                {initiales}
              </AvatarFallback>
            </Avatar>
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align='end' className='w-56'>
          <DropdownMenuLabel className='font-normal'>
            <div className='grid text-sm leading-tight'>
              <span className='truncate font-semibold'>{nom || '…'}</span>
              {moi?.email && (
                <span className='truncate text-xs text-muted-foreground'>
                  {moi.email}
                </span>
              )}
            </div>
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuItem asChild>
            <Link to='/profil'>
              <UserRound aria-hidden />
              Profil
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link to='/progres'>
              <ChartLine aria-hidden />
              Progrès
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link to='/classement'>
              <Trophy aria-hidden />
              Classement
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link to='/banque'>
              <Library aria-hidden />
              Banque de questions
            </Link>
          </DropdownMenuItem>
          {moi?.peut_valider && (
            <>
              <DropdownMenuSeparator />
              <DropdownMenuItem asChild>
                <Link to='/validation'>
                  <ShieldCheck aria-hidden />
                  Espace validation
                </Link>
              </DropdownMenuItem>
            </>
          )}
          <DropdownMenuSeparator />
          <DropdownMenuItem
            variant='destructive'
            onClick={() => setOuvert(true)}
          >
            <LogOut aria-hidden />
            Se déconnecter
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <SignOutDialog open={!!ouvert} onOpenChange={setOuvert} />
    </>
  )
}
