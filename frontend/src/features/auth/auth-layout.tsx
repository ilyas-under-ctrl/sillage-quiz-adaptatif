import { Check } from 'lucide-react'
import { MARQUE_SIGNATURE } from '@/lib/app'
import { LogoSillage } from '@/components/marque/logo'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { useEspaceEtudiant } from '@/features/etudiant/espace'

/** One-line promise of Sillage (DESIGN.md: follow the trail of those who passed). */
const PROMESSE = 'Suis la trace de ceux qui ont réussi l’ENSA et l’ENSAM.'

/** What the app actually does, as shipped (bank corrections, adaptive path, diagnostics). */
const ATOUTS = [
  'Les questions des concours ENSA et ENSAM, avec leur correction',
  'Un parcours qui s’adapte à chacune de tes réponses',
  'Des tests diagnostiques et des concours blancs pour te situer',
]

type AuthLayoutProps = {
  /** Page title (the h1), e.g. "Connexion". */
  titre: string
  /** One line under the title, typically the link to the other auth page. */
  description?: React.ReactNode
  children: React.ReactNode
}

/**
 * Sign-in / sign-up frame on the student (Sillage) tokens.
 * Desktop: brand panel on the left, form on the right. Phone: logo and promise above the form.
 */
export function AuthLayout({ titre, description, children }: AuthLayoutProps) {
  useEspaceEtudiant()
  return (
    <div className='grid min-h-svh bg-background lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]'>
      <aside className='hidden border-e bg-muted lg:sticky lg:top-0 lg:flex lg:h-svh lg:flex-col lg:justify-between lg:px-12 lg:py-10 xl:px-16'>
        <LogoSillage
          variant='full'
          anime
          className='text-2xl text-foreground'
        />
        <div className='max-w-md'>
          <Apparition
            as='p'
            delai={0.15}
            className='font-manrope text-4xl leading-tight font-bold tracking-tight text-balance text-foreground'
          >
            {PROMESSE}
          </Apparition>
          <Cascade as='ul' delai={0.35} pas={0.06} className='mt-8 space-y-4'>
            {ATOUTS.map((atout) => (
              <Apparition
                as='li'
                key={atout}
                className='flex items-start gap-3 text-base text-pretty text-foreground'
              >
                <span
                  aria-hidden
                  className='mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-primary text-primary-foreground'
                >
                  <Check className='size-3' strokeWidth={3} />
                </span>
                {atout}
              </Apparition>
            ))}
          </Cascade>
        </div>
        <Apparition
          as='p'
          delai={0.6}
          className='text-sm font-medium text-muted-foreground'
        >
          {MARQUE_SIGNATURE}
        </Apparition>
      </aside>

      <main className='flex min-w-0 flex-col items-center justify-center px-4 py-10 sm:px-8'>
        <div className='w-full max-w-sm'>
          <div className='mb-10 flex flex-col items-center gap-2 text-center lg:hidden'>
            <LogoSillage
              variant='full'
              anime
              className='text-3xl text-foreground'
            />
            <Apparition
              as='p'
              delai={0.2}
              className='max-w-72 text-sm text-balance text-muted-foreground'
            >
              {PROMESSE}
            </Apparition>
          </div>
          <Apparition delai={0.1}>
            <h1 className='font-manrope text-2xl font-bold tracking-tight text-balance'>
              {titre}
            </h1>
            {description && (
              <p className='mt-1.5 text-sm text-pretty text-muted-foreground'>
                {description}
              </p>
            )}
            <div className='mt-7'>{children}</div>
          </Apparition>
        </div>
      </main>
    </div>
  )
}
