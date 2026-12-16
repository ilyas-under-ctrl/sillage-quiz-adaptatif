import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import {
  ArrowRight,
  Check,
  ClipboardCheck,
  Loader2,
  Map as IconeCarte,
  Play,
  RotateCcw,
  Timer,
} from 'lucide-react'
import { motion } from 'motion/react'
import { api } from '@/lib/api'
import { LIBELLE_MATIERE, PORTEES } from '@/lib/libelles'
import type {
  Annale,
  Apprenant,
  JourActivite,
  TableauDeBord,
} from '@/lib/types'
import { cn } from '@/lib/utils'
import { useMoi } from '@/hooks/use-moi'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Chargement, Erreur } from '@/components/etats'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import { DUREE, EASE_SILLAGE } from '@/components/mouvement/reglages'
import { TraceProgression } from '@/components/mouvement/trace-progression'
import { useDemarrerSession } from '@/features/quiz/api'
import { useActivite, useAnnales, useApprenant } from './api'
import { Flamme } from './commun'
import {
  dateLocale,
  isoLocal,
  jourCourt,
  libelleCible,
  nombre,
  pluriel,
  salutation,
} from './libelles'

export function Accueil() {
  const { data: moi } = useMoi()
  const apprenant = useApprenant()
  const prenom = moi?.first_name || moi?.username || ''

  return (
    <main className='space-y-5 px-4 py-6'>
      <Apparition as='header'>
        <h1 className='font-manrope text-2xl font-bold tracking-tight text-balance md:text-3xl'>
          {salutation()}
          {prenom && `, ${prenom}`}
        </h1>
        {apprenant.data && (
          <p className='mt-1.5 text-sm text-pretty text-muted-foreground md:text-base'>
            {sousTitre(apprenant.data)}
          </p>
        )}
      </Apparition>

      {apprenant.isPending ? (
        <Chargement lignes={4} />
      ) : apprenant.isError ? (
        <Erreur
          erreur={apprenant.error}
          reessayer={() => apprenant.refetch()}
        />
      ) : (
        <Cascade className='space-y-4' delai={0.08}>
          <Apparition>
            <CarteContinuer apprenant={apprenant.data} />
          </Apparition>
          <CarteDiagnostic />
          <Apparition className='grid gap-4 sm:grid-cols-2'>
            <CarteRevisions dues={apprenant.data.revisions_dues} />
            <CarteConcoursBlanc apprenant={apprenant.data} />
          </Apparition>
          <Apparition>
            <BlocRegularite apprenant={apprenant.data} />
          </Apparition>
        </Cascade>
      )}
    </main>
  )
}

function sousTitre(a: Apprenant): string {
  const j = a.jours_avant_concours
  const compte =
    a.date_concours && j != null && j > 0
      ? `J−${j} avant le concours ${libelleCible(a.concours_cible)}. `
      : ''
  if (a.aujourdhui.objectif_atteint) return `${compte}Objectif du jour atteint.`
  if (a.serie.actuelle > 0 && !a.serie.aujourdhui_fait)
    return `${compte}Une séance aujourd'hui garde ta série de ${pluriel(a.serie.actuelle, 'jour')}.`
  return `${compte}Un peu chaque jour, c'est ce qui compte.`
}

/** Hero: the next step as the one primary action, today's goal and streak below. */
function CarteContinuer({ apprenant }: { apprenant: Apprenant }) {
  const demarrer = useDemarrerSession()
  const reco = apprenant.recommandation
  // Séance 1 of the recommended chapter has never been finished: nothing to "resume".
  const premiere = !reco || reco.lecon <= 1
  return (
    <section
      aria-labelledby='continuer-titre'
      className='overflow-hidden rounded-2xl border bg-card shadow-xs'
    >
      <div
        className={cn(
          'p-5 sm:p-6',
          reco && 'bg-primary text-primary-foreground'
        )}
      >
        {reco ? (
          <>
            <p className='text-xs font-semibold tracking-wider uppercase opacity-90'>
              {premiere ? 'Chapitre conseillé' : 'Reprendre'}
            </p>
            <h2
              id='continuer-titre'
              className='mt-1 font-manrope text-xl font-bold tracking-tight text-balance sm:text-2xl'
            >
              {reco.nom}
            </h2>
            <div className='mt-2 flex flex-wrap items-center gap-x-3 gap-y-2'>
              <p className='text-sm tabular-nums opacity-90'>
                {LIBELLE_MATIERE[reco.matiere] ?? reco.matiere} · séance{' '}
                {reco.lecon} sur 5
              </p>
              <Seances faites={reco.lecon - 1} />
            </div>
            <div className='mt-5 flex flex-col gap-2 sm:flex-row'>
              <Button
                className='h-12 bg-primary-foreground text-base text-primary hover:bg-primary-foreground/90 sm:px-7'
                disabled={demarrer.isPending}
                onClick={() =>
                  demarrer.mutate({
                    mode: 'lecon',
                    matiere: reco.matiere,
                    chapitre: reco.chapitre,
                  })
                }
              >
                {demarrer.isPending ? (
                  <Loader2 className='animate-spin' />
                ) : (
                  <Play aria-hidden className='fill-current' />
                )}
                {premiere ? 'Commencer' : 'Continuer'}
              </Button>
              <Button
                asChild
                variant='ghost'
                className='h-12 hover:bg-primary-foreground/10 hover:text-primary-foreground'
              >
                <Link
                  to='/parcours/$matiere/$chapitre'
                  params={{ matiere: reco.matiere, chapitre: reco.chapitre }}
                >
                  Voir le chapitre
                  <ArrowRight aria-hidden />
                </Link>
              </Button>
            </div>
          </>
        ) : (
          <>
            <h2
              id='continuer-titre'
              className='font-manrope text-xl font-bold tracking-tight text-balance'
            >
              Choisis un chapitre
            </h2>
            <p className='mt-1 text-sm text-pretty text-muted-foreground'>
              Ouvre le cours d'une matière et lance une séance d'entraînement.
            </p>
            <Button asChild className='mt-5 h-12 w-full text-base sm:w-auto'>
              <Link to='/parcours'>
                <IconeCarte aria-hidden />
                Voir le parcours
              </Link>
            </Button>
          </>
        )}
      </div>
      <Aujourdhui apprenant={apprenant} />
    </section>
  )
}

/** Five quiet ticks: séances already done in the recommended chapter. */
function Seances({ faites }: { faites: number }) {
  return (
    <span className='flex gap-1' aria-hidden>
      {Array.from({ length: 5 }, (_, i) => (
        <span
          key={i}
          className={cn(
            'h-1.5 w-4 rounded-full',
            i < faites
              ? 'bg-primary-foreground'
              : i === faites
                ? 'bg-primary-foreground/45'
                : 'bg-primary-foreground/20'
          )}
        />
      ))}
    </span>
  )
}

/** Hero footer: today's goal drawn as the Sillage trail, and the streak. */
function Aujourdhui({ apprenant: a }: { apprenant: Apprenant }) {
  const { xp, objectif_atteint } = a.aujourdhui
  const objectif = a.aujourdhui.objectif || a.objectif_xp_jour
  return (
    <dl className='grid grid-cols-[minmax(0,1fr)_auto] items-end gap-x-6 border-t bg-muted/40 px-5 py-4 sm:px-6'>
      <div className='min-w-0'>
        <dt className='flex flex-wrap items-center gap-x-1.5 text-xs text-muted-foreground'>
          Objectif du jour
          {objectif_atteint && (
            <span className='inline-flex items-center gap-0.5 font-medium text-juste-texte'>
              <Check className='size-3.5' strokeWidth={3} aria-hidden />
              atteint
            </span>
          )}
        </dt>
        <dd className='mt-0.5'>
          <span className='text-sm font-semibold'>
            <NombreAnime value={xp} />
            <span className='text-muted-foreground tabular-nums'>
              {' '}
              / {objectif} XP
            </span>
          </span>
          <TraceProgression
            value={xp}
            max={objectif}
            label='Objectif du jour'
            valueText={`${xp} XP sur ${objectif} aujourd'hui`}
            className='mt-1 w-full max-w-72'
          />
        </dd>
      </div>
      <div className='pb-1 text-end'>
        <dt className='text-xs text-muted-foreground'>Série</dt>
        <dd className='mt-0.5 flex items-center justify-end gap-1.5 font-manrope text-lg font-bold'>
          <Flamme actif={a.serie.aujourdhui_fait} className='size-5' />
          <NombreAnime value={a.serie.actuelle} />
          <span className='text-sm font-medium text-muted-foreground'>
            {a.serie.actuelle > 1 ? 'jours' : 'jour'}
          </span>
        </dd>
      </div>
    </dl>
  )
}

/** Diagnostic offer for subjects never measured (skipped at onboarding, or new subject). */
function CarteDiagnostic() {
  const demarrer = useDemarrerSession()
  const tableau = useQuery({
    queryKey: ['tableau-de-bord'],
    queryFn: async () =>
      (await api.get<TableauDeBord>('/api/tableau-de-bord/')).data,
  })
  const aFaire = PORTEES.filter((p) => {
    const d = tableau.data?.matieres[p.id]?.diagnostic
    return !!d?.prochaine_forme && d.faits.length === 0
  })
  if (!aFaire.length) return null
  return (
    <Apparition
      as='section'
      aria-labelledby='diagnostic-titre'
      className='rounded-2xl border bg-card p-5'
    >
      <div className='flex items-start gap-3'>
        <span
          aria-hidden
          className='grid size-10 shrink-0 place-items-center rounded-full bg-indice-surface text-indice-texte'
        >
          <ClipboardCheck className='size-5' />
        </span>
        <div className='min-w-0'>
          <h2 id='diagnostic-titre' className='font-manrope font-bold'>
            Mesure ton niveau de départ
          </h2>
          <p className='mt-1 text-sm text-pretty text-muted-foreground'>
            Un court test diagnostique par matière. Il situe ton niveau et sert
            de point de comparaison pour voir tes progrès.
          </p>
        </div>
      </div>
      <div className='mt-4 flex flex-col gap-2 sm:flex-row sm:ps-13'>
        {aFaire.map((p) => (
          <Button
            key={p.id}
            variant='outline'
            className='h-11'
            disabled={demarrer.isPending}
            onClick={() =>
              demarrer.mutate({ mode: 'diagnostic', matiere: p.id })
            }
          >
            {demarrer.isPending &&
            demarrer.variables?.mode === 'diagnostic' &&
            demarrer.variables.matiere === p.id ? (
              <Loader2 className='animate-spin' />
            ) : (
              <ClipboardCheck aria-hidden />
            )}
            Test · {p.libelle}
          </Button>
        ))}
      </div>
    </Apparition>
  )
}

function EnTeteCarte({
  id,
  titre,
  icone: Icone,
}: {
  id: string
  titre: string
  icone: React.ElementType
}) {
  return (
    <div className='flex items-center justify-between gap-3'>
      <h2 id={id} className='font-manrope font-bold'>
        {titre}
      </h2>
      <Icone className='size-5 shrink-0 text-muted-foreground' aria-hidden />
    </div>
  )
}

function CarteRevisions({ dues }: { dues: number }) {
  const demarrer = useDemarrerSession()
  return (
    <section
      aria-labelledby='revisions-titre'
      className='flex flex-col rounded-2xl border bg-card p-5'
    >
      <EnTeteCarte
        id='revisions-titre'
        titre='Révisions du jour'
        icone={RotateCcw}
      />
      {dues > 0 ? (
        <>
          <p className='mt-3 font-manrope text-4xl leading-none font-bold'>
            <NombreAnime value={dues} />
          </p>
          <p className='mt-1.5 text-sm text-muted-foreground'>
            {`question${dues > 1 ? 's' : ''} ratée${dues > 1 ? 's' : ''} à revoir`}
          </p>
        </>
      ) : (
        <p className='mt-2 text-sm text-pretty text-muted-foreground'>
          Rien à revoir aujourd'hui. Les questions ratées reviennent ici au bon
          moment pour ne pas les oublier.
        </p>
      )}
      <div className='mt-auto pt-5'>
        {dues > 0 ? (
          <Button
            className='h-11 w-full'
            disabled={demarrer.isPending}
            onClick={() =>
              demarrer.mutate({ mode: 'revision', matiere: 'toutes' })
            }
          >
            {demarrer.isPending && <Loader2 className='animate-spin' />}
            Réviser maintenant
          </Button>
        ) : (
          <Button asChild variant='outline' className='h-11 w-full'>
            <Link to='/revisions'>Voir mes révisions</Link>
          </Button>
        )}
      </div>
    </section>
  )
}

function CarteConcoursBlanc({ apprenant }: { apprenant: Apprenant }) {
  const annales = useAnnales()
  const cible = apprenant.concours_cible
  const liste = (annales.data ?? []).filter(
    (a) => !cible || a.concours === cible
  )
  const suggestion: Annale | undefined =
    liste.find((a) => a.tentatives === 0) ?? liste[0]
  return (
    <section
      aria-labelledby='concours-blanc-titre'
      className='flex flex-col rounded-2xl border bg-card p-5'
    >
      <EnTeteCarte
        id='concours-blanc-titre'
        titre='Concours blanc'
        icone={Timer}
      />
      {annales.isPending ? (
        <Skeleton className='mt-3 h-14 w-full' />
      ) : suggestion ? (
        <div className='mt-3'>
          <p className='font-manrope text-xl font-bold tabular-nums'>
            {suggestion.concours} {suggestion.annee}
          </p>
          <p className='mt-0.5 text-sm text-muted-foreground tabular-nums'>
            {suggestion.matiere_libelle} · {suggestion.nb_questions} questions ·{' '}
            {suggestion.duree_minutes} min
          </p>
          {suggestion.meilleur_bareme != null && (
            <p className='text-sm text-muted-foreground tabular-nums'>
              Meilleur score : {suggestion.meilleur_bareme} pts
            </p>
          )}
        </div>
      ) : (
        <p className='mt-2 text-sm text-pretty text-muted-foreground'>
          Passe une vraie épreuve, chronométrée et notée au barème officiel.
        </p>
      )}
      <div className='mt-auto pt-5'>
        <Button asChild variant='outline' className='h-11 w-full'>
          <Link to='/concours-blancs' search={cible ? { concours: cible } : {}}>
            Choisir une épreuve
          </Link>
        </Button>
      </div>
    </section>
  )
}

const JOURS = ['L', 'M', 'M', 'J', 'V', 'S', 'D']
const JOURS_LONGS = [
  'lundi',
  'mardi',
  'mercredi',
  'jeudi',
  'vendredi',
  'samedi',
  'dimanche',
]

/** This week at a glance, exam countdown and records (goal and streak live in the hero). */
function BlocRegularite({ apprenant: a }: { apprenant: Apprenant }) {
  const jours = a.jours_avant_concours
  return (
    <section
      aria-labelledby='regularite-titre'
      className='rounded-2xl border bg-card p-5'
    >
      <div className='flex items-start justify-between gap-3'>
        <h2 id='regularite-titre' className='font-manrope font-bold'>
          Régularité
        </h2>
        <dl className='text-end'>
          <dt className='text-xs text-muted-foreground'>
            {a.date_concours ? 'Concours' : 'Date du concours'}
          </dt>
          <dd className='font-manrope text-sm font-bold tabular-nums'>
            {a.date_concours && jours != null ? (
              jours > 0 ? (
                `J−${jours}`
              ) : (
                jourCourt(a.date_concours)
              )
            ) : (
              <Link
                to='/profil'
                hash='date-concours'
                className='-me-2 inline-flex min-h-10 items-center rounded-md px-2 font-sans font-medium text-primary underline-offset-4 hover:underline focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none'
              >
                Ajouter
              </Link>
            )}
          </dd>
        </dl>
      </div>
      <Semaine />
      {a.xp_total === 0 ? (
        <p className='mt-4 text-xs text-muted-foreground'>
          Ta première séance lance ta série de jours.
        </p>
      ) : (
        <p className='mt-4 text-xs text-muted-foreground tabular-nums'>
          Record : {pluriel(a.serie.record, 'jour')}
          {a.serie.gels > 0 &&
            ` · ${pluriel(a.serie.gels, 'jour')} de pause protégé${a.serie.gels > 1 ? 's' : ''}`}
          {' · '}
          {nombre(a.xp_total)} XP au total
        </p>
      )}
    </section>
  )
}

function Semaine() {
  const activite = useActivite(7)
  const aujourdhui = new Date()
  const lundi = new Date(
    aujourdhui.getFullYear(),
    aujourdhui.getMonth(),
    aujourdhui.getDate() - ((aujourdhui.getDay() + 6) % 7)
  )
  const parDate = new Map<string, JourActivite>(
    (activite.data ?? []).map((j) => [j.date, j])
  )
  const isoAujourdhui = isoLocal(aujourdhui)
  if (activite.isError) return null
  return (
    <ol className='mt-4 grid grid-cols-7 gap-1' aria-label='Cette semaine'>
      {JOURS.map((lettre, i) => {
        const d = new Date(
          lundi.getFullYear(),
          lundi.getMonth(),
          lundi.getDate() + i
        )
        const iso = isoLocal(d)
        const j = parDate.get(iso)
        const futur = dateLocale(iso) > dateLocale(isoAujourdhui)
        const actif = (j?.questions ?? 0) > 0
        const atteint = !!j?.objectif_atteint
        const estAujourdhui = iso === isoAujourdhui
        return (
          <li
            key={iso}
            className='flex flex-col items-center gap-1.5'
            aria-label={`${JOURS_LONGS[i]} : ${
              futur
                ? 'à venir'
                : actif
                  ? `${j?.xp ?? 0} XP${atteint ? ', objectif atteint' : ''}`
                  : 'pas d’activité'
            }`}
          >
            <span
              aria-hidden
              className={cn(
                'text-[11px] text-muted-foreground',
                estAujourdhui && 'font-semibold text-foreground'
              )}
            >
              {lettre}
            </span>
            {/* Shape carries the state: filled + check = goal met, ring + dot = active, dashed = to come. */}
            <motion.span
              key={`${actif}-${atteint}`}
              aria-hidden
              initial={{ opacity: 0, scale: 0.6 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{
                duration: DUREE.micro,
                ease: EASE_SILLAGE,
                delay: 0.2 + i * 0.04,
              }}
              className={cn(
                'grid size-7 place-items-center rounded-full border',
                atteint
                  ? 'border-primary bg-primary text-primary-foreground'
                  : actif
                    ? 'border-primary/60 text-primary'
                    : futur
                      ? 'border-dashed border-muted-foreground/40'
                      : 'border-border bg-muted/60',
                estAujourdhui &&
                  !atteint &&
                  'ring-2 ring-primary/25 ring-offset-1 ring-offset-card'
              )}
            >
              {atteint ? (
                <Check className='size-3.5' strokeWidth={3} />
              ) : actif ? (
                <span className='size-1.5 rounded-full bg-current' />
              ) : null}
            </motion.span>
          </li>
        )
      })}
    </ol>
  )
}
