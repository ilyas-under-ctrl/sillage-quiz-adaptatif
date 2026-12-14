import { Link, useParams } from '@tanstack/react-router'
import { Check, ChevronRight, Clock, Loader2, Play } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import type { Parcours, Portee, Unite } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Erreur, Vide } from '@/components/etats'
import { Apparition } from '@/components/mouvement/apparition'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import {
  EASE_SILLAGE,
  PAS_CASCADE,
  RESSORT,
  variantesApparition,
} from '@/components/mouvement/reglages'
import { useDemarrerSession } from '@/features/quiz/api'
import { useParcours } from './api'
import { Anneau, Paliers } from './commun'
import { LIBELLE_STATUT_UNITE, MATIERES_PARCOURS, pluriel } from './libelles'
import { PageHeader } from './page-header'

export function PageParcours() {
  const { matiere } = useParams({
    from: '/_authenticated/_etudiant/parcours/$matiere/',
  })
  const portee = matiere as Portee
  const requete = useParcours(portee)

  return (
    <main>
      <PageHeader titre='Parcours' />
      <div className='px-4 pt-3'>
        <SelecteurMatiere actuelle={portee} />
      </div>
      <div className='space-y-6 px-4 py-5'>
        {requete.isPending ? (
          <div className='space-y-3' aria-busy='true'>
            <Skeleton className='h-32 w-full rounded-2xl' />
            {Array.from({ length: 5 }, (_, i) => (
              <div key={i} className='flex gap-4 px-3'>
                <Skeleton className='size-10 shrink-0 rounded-full' />
                <Skeleton className='h-16 flex-1 rounded-xl' />
              </div>
            ))}
          </div>
        ) : requete.isError ? (
          <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
        ) : requete.data.unites.length === 0 ? (
          <Vide titre='Aucun chapitre pour le moment' />
        ) : (
          // Keyed by subject so switching subjects replays the entrance.
          <div key={portee} className='space-y-6'>
            <Resume parcours={requete.data} />
            <Plan parcours={requete.data} />
          </div>
        )}
      </div>
    </main>
  )
}

/** Two equal segments with one sliding highlight (no measurement needed). */
function SelecteurMatiere({ actuelle }: { actuelle: Portee }) {
  const index = Math.max(
    0,
    MATIERES_PARCOURS.findIndex((m) => m.id === actuelle)
  )
  return (
    <nav
      aria-label='Matière'
      className='relative grid w-full rounded-xl border bg-card p-1 sm:w-96'
      style={{
        gridTemplateColumns: `repeat(${MATIERES_PARCOURS.length}, minmax(0, 1fr))`,
      }}
    >
      <motion.span
        aria-hidden
        className='absolute inset-y-1 start-1 rounded-lg bg-primary shadow-xs'
        style={{
          width: `calc((100% - 0.5rem) / ${MATIERES_PARCOURS.length})`,
        }}
        initial={false}
        animate={{ x: `${index * 100}%` }}
        transition={RESSORT}
      />
      {MATIERES_PARCOURS.map((m) => (
        <Link
          key={m.id}
          to='/parcours/$matiere'
          params={{ matiere: m.id }}
          aria-current={m.id === actuelle ? 'page' : undefined}
          className={cn(
            'relative flex h-10 pression items-center justify-center rounded-lg px-3 text-sm font-medium whitespace-nowrap',
            'focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none',
            m.id === actuelle
              ? 'text-primary-foreground'
              : 'text-muted-foreground hover:text-foreground'
          )}
        >
          {m.libelle}
        </Link>
      ))}
    </nav>
  )
}

function Resume({ parcours }: { parcours: Parcours }) {
  const demarrer = useDemarrerSession()
  const actives = parcours.unites.filter((u) => u.nb_questions > 0)
  const maitrisees = actives.filter((u) => u.statut === 'maitrisee').length
  const reco = parcours.unites.find((u) => u.recommandee)
  return (
    <Apparition
      as='section'
      aria-label='Progression dans la matière'
      className='overflow-hidden rounded-2xl border bg-card'
    >
      <div className='p-5'>
        <div className='flex items-end justify-between gap-3'>
          <div className='min-w-0'>
            <p className='text-sm font-medium'>Progression du cours</p>
            <p className='mt-0.5 text-sm text-muted-foreground tabular-nums'>
              {pluriel(maitrisees, 'chapitre maîtrisé', 'chapitres maîtrisés')}{' '}
              sur {actives.length}
            </p>
          </div>
          <p className='font-manrope text-3xl leading-none font-bold'>
            <NombreAnime value={parcours.progression} />
            <span className='ms-0.5 text-lg text-muted-foreground'>%</span>
          </p>
        </div>
        <Barre valeur={parcours.progression} className='mt-4 h-2' />
      </div>
      {reco && (
        <div className='flex flex-col gap-3 border-t bg-muted/40 px-5 py-4 sm:flex-row sm:items-center'>
          <div className='min-w-0 flex-1'>
            <p className='text-xs font-medium text-primary'>
              Chapitre conseillé
            </p>
            <p className='font-manrope font-bold text-balance'>{reco.nom}</p>
          </div>
          <Button
            className='h-11 shrink-0 sm:px-6'
            disabled={demarrer.isPending}
            onClick={() =>
              demarrer.mutate({
                mode: 'lecon',
                matiere: parcours.matiere,
                chapitre: reco.code,
              })
            }
          >
            {demarrer.isPending ? (
              <Loader2 className='animate-spin' />
            ) : (
              <Play aria-hidden className='fill-current' />
            )}
            S'entraîner
          </Button>
        </div>
      )}
    </Apparition>
  )
}

/** Plain progress bar that grows from the left on mount (transform only). */
function Barre({ valeur, className }: { valeur: number; className?: string }) {
  const reduit = useReducedMotion()
  const echelle = Math.max(0, Math.min(100, valeur)) / 100
  return (
    <div
      className={cn('h-1.5 overflow-hidden rounded-full bg-muted', className)}
      aria-hidden
    >
      <motion.div
        className='h-full origin-left rounded-full bg-primary'
        initial={reduit ? false : { scaleX: 0 }}
        animate={{ scaleX: echelle }}
        transition={{ duration: 0.7, ease: EASE_SILLAGE, delay: 0.15 }}
      />
    </div>
  )
}

/**
 * Course outline as the Sillage trail: one node per chapter, linked by a
 * vertical wake that is solid where the student has already been.
 */
function Plan({ parcours }: { parcours: Parcours }) {
  const unites = parcours.unites
  return (
    <ol aria-label='Chapitres du cours' className='-mx-1'>
      {unites.map((u, i) => (
        <motion.li
          key={u.code}
          variants={variantesApparition}
          initial='cache'
          whileInView='visible'
          viewport={{ once: true, margin: '0px 0px -40px 0px' }}
          custom={i < 8 ? i * PAS_CASCADE : 0}
        >
          <Ligne
            unite={u}
            matiere={parcours.matiere}
            suivante={unites[i + 1]}
          />
        </motion.li>
      ))}
    </ol>
  )
}

/** The wake behind a node is solid once the student has passed through it. */
function estParcourue(u: Unite) {
  return u.nb_questions > 0 && u.statut !== 'a_commencer'
}

function Ligne({
  unite: u,
  matiere,
  suivante,
}: {
  unite: Unite
  matiere: Portee
  suivante?: Unite
}) {
  const bientot = u.nb_questions === 0
  const conseille = u.recommandee && !bientot
  const contenu = (
    <>
      <span className='flex w-10 shrink-0 flex-col items-center self-stretch'>
        <span className='pt-3'>
          <Noeud unite={u} />
        </span>
        {suivante && (
          <Segment
            plein={estParcourue(u) && estParcourue(suivante)}
            vers={estParcourue(u) && !estParcourue(suivante)}
          />
        )}
      </span>
      <span
        className={cn(
          'min-w-0 flex-1 pt-3',
          suivante ? 'pb-6' : 'pb-3',
          conseille && 'pb-4'
        )}
      >
        <span className='flex flex-wrap items-center gap-x-2 gap-y-1'>
          <span className='text-xs font-medium text-muted-foreground tabular-nums'>
            {String(u.ordre).padStart(2, '0')}
          </span>
          {conseille && (
            <span className='rounded-full bg-primary px-2 py-0.5 text-xs font-medium text-primary-foreground'>
              Conseillé
            </span>
          )}
        </span>
        <span
          className={cn(
            'mt-0.5 block font-medium text-balance',
            conseille && 'font-manrope text-lg font-bold',
            bientot && 'text-muted-foreground'
          )}
        >
          {u.nom}
        </span>
        {bientot ? (
          <span className='mt-1 flex items-center gap-1.5 text-sm text-muted-foreground'>
            <Clock className='size-3.5' aria-hidden />
            Bientôt disponible
          </span>
        ) : (
          <span className='mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground'>
            <span
              className={cn(
                'font-medium',
                u.statut === 'maitrisee' && 'text-juste-texte',
                u.statut === 'en_cours' && 'text-primary'
              )}
            >
              {LIBELLE_STATUT_UNITE[u.statut]}
              {u.maitrise != null && (
                <span className='tabular-nums'> · {u.maitrise} %</span>
              )}
            </span>
            <Paliers n={u.couronnes} />
            <span className='tabular-nums'>
              {pluriel(u.nb_questions, 'question')}
            </span>
          </span>
        )}
      </span>
      {!bientot && (
        <ChevronRight
          className='mt-5 size-5 shrink-0 text-muted-foreground transition-transform duration-200 group-hover:translate-x-0.5 motion-reduce:transition-none'
          aria-hidden
        />
      )}
    </>
  )

  const classe = cn(
    'flex w-full items-start gap-3 rounded-xl px-3 text-start',
    conseille && 'bg-primary/5'
  )

  if (bientot)
    return (
      <div className={classe} aria-disabled='true'>
        {contenu}
      </div>
    )
  return (
    <Link
      to='/parcours/$matiere/$chapitre'
      params={{ matiere, chapitre: u.code }}
      className={cn(
        classe,
        'group pression hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none focus-visible:ring-inset'
      )}
    >
      {contenu}
    </Link>
  )
}

/**
 * Chapter node; the shape carries the state, colour only reinforces it:
 * mastered = filled disc with a check, in progress = partial ring,
 * to start = empty ring, coming soon = dashed ring with a clock.
 */
function Noeud({ unite: u }: { unite: Unite }) {
  if (u.nb_questions === 0)
    return (
      <span
        aria-hidden
        className='grid size-10 place-items-center rounded-full border-2 border-dashed border-muted-foreground/40 text-muted-foreground'
      >
        <Clock className='size-4' />
      </span>
    )
  if (u.statut === 'maitrisee')
    return (
      <span
        aria-hidden
        className='grid size-10 place-items-center rounded-full bg-primary text-primary-foreground'
      >
        <Check className='size-5' strokeWidth={3} />
      </span>
    )
  if (u.statut === 'en_cours')
    return (
      <Anneau
        valeur={(u.maitrise ?? 0) / 100}
        taille={40}
        epaisseur={3}
        className={cn(
          'rounded-full bg-card',
          u.recommandee && 'ring-4 ring-primary/15'
        )}
      >
        <span className='size-2.5 rounded-full bg-primary' />
      </Anneau>
    )
  return (
    <span
      aria-hidden
      className={cn(
        'grid size-10 place-items-center rounded-full border-2 bg-card text-sm font-semibold tabular-nums',
        u.recommandee
          ? 'border-primary text-primary ring-4 ring-primary/15'
          : 'border-border text-muted-foreground'
      )}
    >
      {u.recommandee ? (
        <span className='size-2.5 rounded-full bg-primary' />
      ) : (
        u.ordre
      )}
    </span>
  )
}

/** One stretch of the wake between two nodes, drawn downwards as it scrolls in. */
function Segment({ plein, vers }: { plein: boolean; vers: boolean }) {
  return (
    <motion.span
      aria-hidden
      className={cn(
        'mt-1 w-0.5 flex-1 origin-top rounded-full',
        plein ? 'bg-primary/70' : vers ? 'bg-primary/35' : 'bg-border'
      )}
      variants={{
        cache: { scaleY: 0 },
        visible: {
          scaleY: 1,
          transition: { duration: 0.5, ease: EASE_SILLAGE, delay: 0.15 },
        },
      }}
    />
  )
}
