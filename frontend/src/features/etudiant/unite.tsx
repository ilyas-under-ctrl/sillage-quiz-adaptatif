import { Link, useNavigate, useParams, useSearch } from '@tanstack/react-router'
import {
  ArrowLeft,
  Check,
  ChevronRight,
  Circle,
  CircleDot,
  FileText,
  Loader2,
  Play,
  ClipboardCheck,
  X,
} from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { statutHttp } from '@/lib/api'
import { LIBELLE_DIFFICULTE, LIBELLE_MATIERE } from '@/lib/libelles'
import type { Portee, UniteDetail } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { MathText } from '@/components/math-text'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import { EASE_SILLAGE } from '@/components/mouvement/reglages'
import { useDemarrerSession } from '@/features/quiz/api'
import { useFiche, useUnite } from './api'
import { Paliers } from './commun'
import { FicheMarkdown } from './fiche-markdown'
import { LIBELLE_STATUT_UNITE, jourCourt, pluriel } from './libelles'

type Onglet = 'lecons' | 'essentiel' | 'annales'

export function PageUnite() {
  const { matiere, chapitre } = useParams({
    from: '/_authenticated/_etudiant/parcours/$matiere/$chapitre',
  })
  const { onglet = 'lecons' } = useSearch({
    from: '/_authenticated/_etudiant/parcours/$matiere/$chapitre',
  })
  const navigate = useNavigate({
    from: '/parcours/$matiere/$chapitre',
  })
  const requete = useUnite(matiere, chapitre)
  const portee = matiere as Portee

  return (
    <main className='px-4 py-4'>
      <Link
        to='/parcours/$matiere'
        params={{ matiere: portee }}
        className='-ms-2 inline-flex min-h-10 pression items-center gap-1.5 rounded-md px-2 text-sm text-muted-foreground hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none'
      >
        <ArrowLeft className='size-4' aria-hidden />
        {LIBELLE_MATIERE[portee]}
      </Link>

      {requete.isPending ? (
        <Chargement lignes={5} className='mt-3' />
      ) : requete.isError ? (
        statutHttp(requete.error) === 404 ? (
          <Vide titre='Unité introuvable' className='mt-3'>
            Ce chapitre n'existe pas dans le parcours.
          </Vide>
        ) : (
          <Erreur
            erreur={requete.error}
            reessayer={() => requete.refetch()}
            className='mt-3'
          />
        )
      ) : (
        <>
          <EnTeteUnite unite={requete.data} />
          <Tabs
            value={onglet}
            onValueChange={(v) =>
              navigate({
                search: { onglet: v === 'lecons' ? undefined : (v as Onglet) },
                replace: true,
              })
            }
            className='mt-5 gap-4'
          >
            <TabsList className='h-11 w-full sm:w-fit'>
              <TabsTrigger value='lecons' className='px-4'>
                Entraînement
              </TabsTrigger>
              <TabsTrigger value='essentiel' className='px-4'>
                L'essentiel
              </TabsTrigger>
              <TabsTrigger value='annales' className='px-4'>
                Annales
                <span className='ms-1 text-xs text-muted-foreground tabular-nums'>
                  {requete.data.annales.length}
                </span>
              </TabsTrigger>
            </TabsList>
            <TabsContent value='lecons'>
              <Apparition>
                <Lecons unite={requete.data} matiere={portee} />
              </Apparition>
            </TabsContent>
            <TabsContent value='essentiel'>
              <Apparition>
                <Essentiel code={chapitre} />
              </Apparition>
            </TabsContent>
            <TabsContent value='annales'>
              <Apparition>
                <Annales unite={requete.data} />
              </Apparition>
            </TabsContent>
          </Tabs>
        </>
      )}
    </main>
  )
}

const ICONE_STATUT = {
  maitrisee: Check,
  en_cours: CircleDot,
  a_commencer: Circle,
} as const

function EnTeteUnite({ unite }: { unite: UniteDetail }) {
  const IconeStatut = ICONE_STATUT[unite.statut] ?? Circle
  return (
    <Cascade as='header' className='mt-2'>
      <Apparition
        as='p'
        className='text-xs font-medium text-muted-foreground tabular-nums'
      >
        Unité {unite.ordre} · {unite.code}
      </Apparition>
      <Apparition>
        <h1 className='mt-0.5 font-manrope text-2xl font-bold tracking-tight text-balance md:text-3xl'>
          {unite.nom}
        </h1>
        <div className='mt-3 flex flex-wrap items-center gap-x-4 gap-y-2'>
          <Badge
            variant='outline'
            className={cn(
              'gap-1 py-1',
              unite.statut === 'maitrisee' &&
                'border-juste/50 bg-juste-surface text-juste-texte',
              unite.statut === 'en_cours' && 'border-primary/40 text-primary'
            )}
          >
            <IconeStatut aria-hidden strokeWidth={2.5} />
            {LIBELLE_STATUT_UNITE[unite.statut]}
          </Badge>
          <Paliers n={unite.couronnes} avecTexte />
        </div>
      </Apparition>
      <Apparition
        as='div'
        className='mt-4 rounded-2xl border bg-card p-4 sm:max-w-md'
      >
        <dl className='grid grid-cols-3 gap-3'>
          <Stat
            libelle='Maîtrise'
            valeur={
              unite.maitrise != null ? (
                <NombreAnime value={unite.maitrise} format={(n) => `${n} %`} />
              ) : (
                '—'
              )
            }
          />
          <Stat
            libelle='Réponses'
            valeur={<NombreAnime value={unite.repondues} />}
            detail={
              unite.repondues ? pluriel(unite.justes, 'juste') : undefined
            }
          />
          <div className='min-w-0'>
            <dt className='text-xs text-muted-foreground'>Évolution</dt>
            <dd className='mt-1'>
              <Sparkline points={unite.historique.map((h) => h.theta)} />
            </dd>
          </div>
        </dl>
      </Apparition>
    </Cascade>
  )
}

function Stat({
  libelle,
  valeur,
  detail,
}: {
  libelle: string
  valeur: React.ReactNode
  detail?: string
}) {
  return (
    <div className='min-w-0'>
      <dt className='text-xs text-muted-foreground'>{libelle}</dt>
      <dd className='font-manrope text-xl font-bold tabular-nums'>{valeur}</dd>
      {detail && (
        <dd className='truncate text-xs text-muted-foreground tabular-nums'>
          {detail}
        </dd>
      )}
    </div>
  )
}

/** Tiny θ trend line, drawn left to right; flat placeholder below two points. */
function Sparkline({ points }: { points: number[] }) {
  const reduit = useReducedMotion()
  const l = 96
  const h = 32
  if (points.length < 2)
    return (
      <span className='text-xs text-muted-foreground'>
        {points.length ? 'Une mesure' : 'Pas encore'}
      </span>
    )
  const min = Math.min(...points, -1)
  const max = Math.max(...points, 1)
  const coords = points.map((p, i) => {
    const x = (i / (points.length - 1)) * (l - 4) + 2
    const y = h - 2 - ((p - min) / (max - min)) * (h - 4)
    return [x, y] as const
  })
  const d = coords
    .map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`)
    .join(' ')
  const [xFin, yFin] = coords[coords.length - 1]
  const hausse = points[points.length - 1] >= points[0]
  return (
    <svg
      width={l}
      height={h}
      viewBox={`0 0 ${l} ${h}`}
      role='img'
      aria-label={hausse ? 'Niveau en hausse' : 'Niveau en baisse'}
      className={cn(
        'max-w-full overflow-visible',
        hausse ? 'text-primary' : 'text-muted-foreground'
      )}
    >
      <motion.path
        d={d}
        fill='none'
        stroke='currentColor'
        strokeWidth={2}
        strokeLinejoin='round'
        strokeLinecap='round'
        initial={reduit ? false : { pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={{ duration: 0.8, ease: EASE_SILLAGE, delay: 0.2 }}
      />
      <motion.circle
        cx={xFin}
        cy={yFin}
        r={3}
        fill='currentColor'
        initial={reduit ? false : { opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.2, delay: 0.95 }}
      />
    </svg>
  )
}

function Lecons({ unite, matiere }: { unite: UniteDetail; matiere: Portee }) {
  const demarrer = useDemarrerSession()
  if (unite.nb_questions === 0)
    return (
      <Vide titre='Bientôt disponible'>
        Les questions de ce chapitre sont en préparation.
      </Vide>
    )

  const lancer = (nbMax?: number) =>
    demarrer.mutate({
      mode: 'lecon',
      matiere,
      chapitre: unite.code,
      ...(nbMax ? { nb_max: nbMax } : {}),
    })
  const total = unite.lecons_total || 5
  const parSeance = Math.min(8, unite.nb_questions)
  const enCours = demarrer.isPending

  return (
    <div className='space-y-3'>
      {unite.nb_questions < 8 && (
        <p className='text-sm text-muted-foreground tabular-nums'>
          {pluriel(
            unite.nb_questions,
            'question disponible',
            'questions disponibles'
          )}{' '}
          pour l'instant dans ce chapitre. Les séances sont courtes, la banque
          s'enrichit au fil des annales.
        </p>
      )}
      <ol aria-label='Séances du chapitre' className='-mx-1'>
        {Array.from({ length: total }, (_, i) => {
          const terminee = i < unite.lecons_terminees
          const prochaine = i === unite.lecons_terminees
          const plusTard = !terminee && !prochaine
          const derniere = i === total - 1
          return (
            <Apparition as='li' key={i} index={i}>
              <button
                type='button'
                disabled={enCours}
                onClick={() => lancer()}
                className={cn(
                  'group flex w-full pression items-stretch gap-3 rounded-xl px-3 text-start hover:bg-accent disabled:opacity-70',
                  'focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none focus-visible:ring-inset',
                  prochaine && 'bg-primary/5'
                )}
              >
                <span className='flex w-10 shrink-0 flex-col items-center'>
                  <span
                    aria-hidden
                    className={cn(
                      'mt-3 grid size-10 shrink-0 place-items-center rounded-full',
                      terminee && 'bg-primary text-primary-foreground',
                      prochaine &&
                        'border-2 border-primary bg-card text-primary ring-4 ring-primary/15',
                      plusTard &&
                        'border-2 border-border bg-card text-muted-foreground'
                    )}
                  >
                    {terminee ? (
                      <Check className='size-5' strokeWidth={3} />
                    ) : prochaine ? (
                      <Play className='size-4 translate-x-px fill-current' />
                    ) : (
                      <span className='text-sm font-semibold tabular-nums'>
                        {i + 1}
                      </span>
                    )}
                  </span>
                  {!derniere && (
                    <span
                      aria-hidden
                      className={cn(
                        'mt-1 min-h-3 w-0.5 flex-1 rounded-full',
                        terminee ? 'bg-primary/60' : 'bg-border'
                      )}
                    />
                  )}
                </span>
                <span
                  className={cn(
                    'flex min-w-0 flex-1 items-center gap-3 pt-3',
                    derniere ? 'pb-3' : 'pb-4'
                  )}
                >
                  <span className='min-w-0 flex-1'>
                    <span className='block font-medium'>Séance {i + 1}</span>
                    <span className='block text-sm text-muted-foreground'>
                      {terminee
                        ? 'Terminée · refaire'
                        : prochaine
                          ? `${pluriel(parSeance, 'question')} adaptée${parSeance > 1 ? 's' : ''} à ton niveau`
                          : pluriel(parSeance, 'question')}
                    </span>
                  </span>
                  {prochaine ? (
                    <span className='inline-flex h-10 shrink-0 items-center gap-1.5 rounded-md bg-primary px-4 text-sm font-semibold text-primary-foreground'>
                      {enCours && demarrer.variables?.nb_max === undefined ? (
                        <Loader2 className='size-4 animate-spin' />
                      ) : null}
                      Commencer
                    </span>
                  ) : (
                    <ChevronRight
                      className='size-5 shrink-0 text-muted-foreground transition-transform duration-200 group-hover:translate-x-0.5 motion-reduce:transition-none'
                      aria-hidden
                    />
                  )}
                </span>
              </button>
            </Apparition>
          )
        })}
      </ol>

      <button
        type='button'
        disabled={enCours}
        onClick={() => lancer(15)}
        className='flex min-h-16 w-full pression items-center gap-3 rounded-xl border bg-card px-4 py-3 text-start hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none disabled:opacity-70'
      >
        <span
          aria-hidden
          className='grid size-10 shrink-0 place-items-center rounded-full bg-indice-surface text-indice-texte'
        >
          {enCours && demarrer.variables?.nb_max === 15 ? (
            <Loader2 className='size-5 animate-spin' />
          ) : (
            <ClipboardCheck className='size-5' />
          )}
        </span>
        <span className='min-w-0 flex-1'>
          <span className='block font-medium'>Test du chapitre</span>
          <span className='block text-sm text-muted-foreground'>
            {pluriel(Math.min(15, unite.nb_questions), 'question')} pour mesurer
            ta maîtrise du chapitre
          </span>
        </span>
        <ChevronRight
          className='size-5 shrink-0 text-muted-foreground'
          aria-hidden
        />
      </button>
    </div>
  )
}

function Essentiel({ code }: { code: string }) {
  const fiche = useFiche(code)
  if (fiche.isPending) return <Chargement lignes={6} />
  if (fiche.isError)
    return statutHttp(fiche.error) === 404 ? (
      <Vide icone={FileText} titre='Fiche bientôt disponible'>
        Le résumé de cours de ce chapitre est en cours de rédaction.
      </Vide>
    ) : (
      <Erreur erreur={fiche.error} reessayer={() => fiche.refetch()} />
    )
  const f = fiche.data
  return (
    <article className='rounded-2xl border bg-card p-5 sm:p-6'>
      <div className='mb-2 flex flex-wrap items-center gap-2'>
        <h2 className='min-w-0 flex-1 font-manrope text-lg font-bold text-balance'>
          {f.titre || f.nom}
        </h2>
        {f.statut === 'a_valider' && (
          <Badge variant='outline' className='text-muted-foreground'>
            À valider
          </Badge>
        )}
      </div>
      {f.statut === 'a_valider' && (
        <p className='mb-4 text-xs text-muted-foreground'>
          Fiche en cours de relecture par l'équipe pédagogique. Signale-nous
          toute erreur.
        </p>
      )}
      <FicheMarkdown contenu={f.contenu} />
    </article>
  )
}

function Annales({ unite }: { unite: UniteDetail }) {
  if (!unite.annales.length)
    return (
      <Vide titre='Aucune annale pour ce chapitre'>
        Les questions d'annales classées dans ce chapitre apparaîtront ici.
      </Vide>
    )
  const faites = unite.annales.filter((a) => a.repondue).length
  return (
    <div className='space-y-2'>
      <p className='text-sm text-muted-foreground tabular-nums'>
        {pluriel(faites, 'question faite', 'questions faites')} sur{' '}
        {unite.annales.length}
      </p>
      <ul className='divide-y overflow-hidden rounded-2xl border bg-card'>
        {unite.annales.map((a) => {
          const Icone = !a.repondue ? Circle : a.correcte ? Check : X
          return (
            <li key={a.cle}>
              <Link
                to='/banque/$cle'
                params={{ cle: a.cle }}
                className='flex min-h-14 pression items-start gap-3 px-4 py-3 hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none focus-visible:ring-inset'
              >
                <span
                  className={cn(
                    'mt-0.5 grid size-6 shrink-0 place-items-center rounded-full',
                    !a.repondue &&
                      'border border-dashed border-muted-foreground text-muted-foreground',
                    a.repondue &&
                      a.correcte &&
                      'bg-juste-surface text-juste-texte ring-1 ring-juste/40',
                    a.repondue &&
                      !a.correcte &&
                      'bg-faux-surface text-faux-texte ring-1 ring-faux/40'
                  )}
                  role='img'
                  aria-label={
                    !a.repondue
                      ? 'Pas encore faite'
                      : a.correcte
                        ? 'Réussie'
                        : 'Ratée'
                  }
                >
                  {a.repondue && <Icone className='size-3.5' strokeWidth={3} />}
                </span>
                <span className='min-w-0 flex-1'>
                  <span className='block text-xs text-muted-foreground tabular-nums'>
                    {a.concours} {a.annee ?? ''} ·{' '}
                    {LIBELLE_DIFFICULTE[a.difficulte_estimee]?.toLowerCase() ??
                      a.difficulte_estimee}
                  </span>
                  <MathText texte={a.enonce} className='line-clamp-2 text-sm' />
                </span>
                <ChevronRight
                  className='mt-1 size-4 shrink-0 text-muted-foreground'
                  aria-hidden
                />
              </Link>
            </li>
          )
        })}
      </ul>
      {unite.historique.length > 0 && (
        <p className='text-xs text-muted-foreground'>
          Dernière mesure du niveau le{' '}
          {jourCourt(unite.historique[unite.historique.length - 1].date)}.
        </p>
      )}
    </div>
  )
}
