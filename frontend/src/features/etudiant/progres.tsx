import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import {
  Check,
  Lock,
  Minus,
  TrendingDown,
  TrendingUp,
  Trophy,
} from 'lucide-react'
import { motion } from 'motion/react'
import { api } from '@/lib/api'
import { PORTEES } from '@/lib/libelles'
import type {
  Apprenant,
  BadgeEtat,
  JourActivite,
  TableauDeBord,
} from '@/lib/types'
import { cn } from '@/lib/utils'
import { Skeleton } from '@/components/ui/skeleton'
import { Chargement, Erreur } from '@/components/etats'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import { EASE_SILLAGE } from '@/components/mouvement/reglages'
import { TraceProgression } from '@/components/mouvement/trace-progression'
import { DetailNiveau } from '@/features/tableau-de-bord'
import { BarreAnimee } from '@/features/tableau-de-bord/barre'
import { useActivite, useApprenant, useBadges, useProfilErreurs } from './api'
import { Flamme, IconeBadge, Section } from './commun'
import {
  dateLocale,
  isoLocal,
  jourCourt,
  libelleCategorieErreur,
  nombre,
  pluriel,
} from './libelles'
import { PageHeader } from './page-header'

const JOURS_CARTE = 120

export function PageProgres() {
  const apprenant = useApprenant()
  return (
    <main>
      <PageHeader titre='Progrès'>
        <Link
          to='/classement'
          className='inline-flex h-10 pression items-center gap-1.5 rounded-md px-3 text-sm font-medium text-primary hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none md:hidden'
        >
          <Trophy className='size-4' aria-hidden />
          Classement
        </Link>
      </PageHeader>
      <div className='space-y-4 px-4 py-4'>
        <Apparition index={0}>
          {apprenant.isPending ? (
            <Chargement lignes={2} />
          ) : apprenant.isError ? (
            <Erreur
              erreur={apprenant.error}
              reessayer={() => apprenant.refetch()}
            />
          ) : (
            <Niveau apprenant={apprenant.data} />
          )}
        </Apparition>
        <Apparition index={1}>
          <CarteActivite />
        </Apparition>
        <Apparition index={2} className='grid items-start gap-4 lg:grid-cols-2'>
          <ScoresEstimes />
          <ErreursFrequentes />
        </Apparition>
        <Apparition index={3}>
          <Badges />
        </Apparition>
        <Apparition
          as='section'
          index={4}
          aria-labelledby='detail-titre'
          className='space-y-3 pt-4'
        >
          <h2
            id='detail-titre'
            className='font-manrope text-lg font-bold tracking-tight text-balance'
          >
            Niveau par matière
          </h2>
          <DetailNiveau />
        </Apparition>
      </div>
    </main>
  )
}

function Niveau({ apprenant: a }: { apprenant: Apprenant }) {
  const span = Math.max(1, a.xp_niveau_suivant - a.xp_niveau_actuel)
  const fait = Math.min(span, Math.max(0, a.xp_total - a.xp_niveau_actuel))
  return (
    <section
      aria-label='Niveau et série'
      className='grid gap-5 rounded-xl border bg-card p-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:p-5'
    >
      <div className='min-w-0'>
        <div className='flex items-end justify-between gap-3'>
          <p className='flex items-baseline gap-2'>
            <span className='text-sm font-medium text-muted-foreground'>
              Niveau
            </span>
            <NombreAnime
              value={a.niveau}
              duree={0.6}
              className='font-manrope text-5xl leading-none font-bold tracking-tight'
            />
          </p>
          <p className='text-sm text-muted-foreground'>
            <NombreAnime
              value={a.xp_total}
              format={nombre}
              className='font-manrope text-xl font-bold text-foreground'
            />{' '}
            XP
          </p>
        </div>
        <TraceProgression
          value={fait}
          max={span}
          label={`Progression vers le niveau ${a.niveau + 1}`}
          valueText={`${nombre(fait)} XP sur ${nombre(span)}`}
          className='mt-3 w-full max-w-xl'
        />
        <p className='mt-1 text-sm text-muted-foreground tabular-nums'>
          Encore{' '}
          <span className='font-medium text-foreground'>
            {nombre(span - fait)} XP
          </span>{' '}
          pour le niveau {a.niveau + 1}
        </p>
      </div>
      <dl className='grid grid-cols-2 gap-4 border-t pt-4 sm:min-w-56 sm:border-s sm:border-t-0 sm:ps-5 sm:pt-0'>
        <div>
          <dt className='text-xs text-muted-foreground'>Série</dt>
          <dd className='mt-1 flex items-center gap-1.5 font-manrope text-2xl font-bold'>
            <Flamme actif={a.serie.aujourdhui_fait} className='size-5' />
            <NombreAnime value={a.serie.actuelle} duree={0.6} />
          </dd>
          <dd className='text-xs text-muted-foreground'>
            {a.serie.aujourdhui_fait
              ? "Validée aujourd'hui"
              : "À valider aujourd'hui"}
          </dd>
        </div>
        <div>
          <dt className='text-xs text-muted-foreground'>Record</dt>
          <dd className='mt-1 font-manrope text-2xl font-bold'>
            <NombreAnime
              value={a.serie.record}
              duree={0.6}
              format={(n) => pluriel(n, 'jour')}
            />
          </dd>
        </div>
      </dl>
    </section>
  )
}

/** Accent scale of the calendar, lightest to fullest (legend uses the same steps). */
const NUANCES = [
  'bg-muted',
  'bg-primary/20',
  'bg-primary/45',
  'bg-primary/70',
  'bg-primary',
] as const

function nuance(j: JourActivite | undefined): string {
  if (!j || j.questions === 0) return NUANCES[0]
  if (j.objectif_atteint) return NUANCES[4]
  if (j.xp >= 50) return NUANCES[3]
  if (j.xp >= 20) return NUANCES[2]
  return NUANCES[1]
}

const MOIS = new Intl.DateTimeFormat('fr-FR', { month: 'short' })
/** Row labels, Monday first; only every other day is named. */
const JOURS_LIGNE = ['Lun', '', 'Mer', '', 'Ven', '', '']

/** GitHub-style calendar of the last 120 days, weeks as columns (Monday first). */
function CarteActivite() {
  const requete = useActivite(JOURS_CARTE)
  const aujourdhui = new Date()
  const isoAujourdhui = isoLocal(aujourdhui)
  const debut = new Date(
    aujourdhui.getFullYear(),
    aujourdhui.getMonth(),
    aujourdhui.getDate() - (JOURS_CARTE - 1)
  )
  debut.setDate(debut.getDate() - ((debut.getDay() + 6) % 7))
  const parDate = new Map((requete.data ?? []).map((j) => [j.date, j] as const))
  const semaines: { iso: string; futur: boolean }[][] = []
  for (
    let d = new Date(debut);
    d <= aujourdhui || semaines[semaines.length - 1]?.length !== 7;
    d.setDate(d.getDate() + 1)
  ) {
    if (!semaines.length || semaines[semaines.length - 1].length === 7)
      semaines.push([])
    semaines[semaines.length - 1].push({
      iso: isoLocal(d),
      futur: d > aujourdhui,
    })
  }
  const actifs = (requete.data ?? []).filter((j) => j.questions > 0).length
  const objectifs = (requete.data ?? []).filter(
    (j) => j.objectif_atteint
  ).length
  const xp = (requete.data ?? []).reduce((s, j) => s + j.xp, 0)

  return (
    <Section
      titre='Activité'
      id='activite-titre'
      action={
        requete.data && (
          <span className='text-sm text-muted-foreground tabular-nums'>
            {pluriel(actifs, 'jour')} actif{actifs > 1 ? 's' : ''} ·{' '}
            {nombre(xp)} XP
          </span>
        )
      }
    >
      {requete.isPending ? (
        <Skeleton className='h-32 w-full' />
      ) : requete.isError ? (
        <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
      ) : (
        <>
          <div className='overflow-x-auto pb-1'>
            <motion.div
              className='inline-flex gap-[3px]'
              role='img'
              aria-label={`${pluriel(actifs, 'jour')} d'activité sur les ${JOURS_CARTE} derniers jours`}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ duration: 0.4, ease: EASE_SILLAGE }}
            >
              <div className='me-1 flex flex-col gap-[3px]' aria-hidden>
                <span className='h-3.5' />
                {JOURS_LIGNE.map((l, i) => (
                  <span
                    key={i}
                    className='flex h-3 items-center text-[10px] leading-none text-muted-foreground sm:h-3.5'
                  >
                    {l}
                  </span>
                ))}
              </div>
              {semaines.map((semaine, i) => {
                const premier = dateLocale(semaine[0].iso)
                const nouveauMois = i === 0 || premier.getDate() <= 7
                return (
                  <div key={semaine[0].iso} className='flex flex-col gap-[3px]'>
                    <span className='h-3.5 text-[10px] leading-none whitespace-nowrap text-muted-foreground'>
                      {nouveauMois ? MOIS.format(premier).replace('.', '') : ''}
                    </span>
                    {semaine.map((c) => {
                      const j = parDate.get(c.iso)
                      return (
                        <span
                          key={c.iso}
                          title={
                            c.futur
                              ? undefined
                              : `${jourCourt(c.iso)} : ${j ? `${j.xp} XP, ${pluriel(j.questions, 'question')}` : 'aucune activité'}`
                          }
                          className={cn(
                            'size-3 rounded-[3px] sm:size-3.5',
                            c.futur ? 'bg-transparent' : nuance(j),
                            c.iso === isoAujourdhui &&
                              'ring-[1.5px] ring-foreground/60 ring-offset-1 ring-offset-card'
                          )}
                        />
                      )
                    })}
                  </div>
                )
              })}
            </motion.div>
          </div>
          <div className='mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 text-xs text-muted-foreground'>
            {actifs === 0 ? (
              <p className='text-pretty'>
                Aucune activité sur cette période. Chaque question répondue
                colore la case du jour.
              </p>
            ) : (
              <p className='tabular-nums'>
                Objectif du jour atteint{' '}
                <span className='font-medium text-foreground'>
                  {pluriel(objectifs, 'fois', 'fois')}
                </span>
              </p>
            )}
            <div className='flex items-center gap-1.5' aria-hidden>
              Moins
              {NUANCES.map((c) => (
                <span key={c} className={cn('size-3 rounded-[3px]', c)} />
              ))}
              Plus
            </div>
          </div>
        </>
      )}
    </Section>
  )
}

/**
 * Silent on error: <DetailNiveau> below reads the same query and shows the
 * error with its retry button, so a second alert here would only repeat it.
 */
function ScoresEstimes() {
  const requete = useQuery({
    queryKey: ['tableau-de-bord'],
    queryFn: async () =>
      (await api.get<TableauDeBord>('/api/tableau-de-bord/')).data,
  })
  if (requete.isPending) return <Skeleton className='h-44 w-full rounded-xl' />
  if (requete.isError) return null
  return (
    <Section titre='Score estimé au concours' id='score-titre'>
      <ul className='grid gap-5 sm:grid-cols-2 sm:gap-0 lg:grid-cols-1 lg:gap-5 sm:[&>li+li]:border-s sm:[&>li+li]:ps-5 lg:[&>li+li]:border-s-0 lg:[&>li+li]:border-t lg:[&>li+li]:ps-0 lg:[&>li+li]:pt-5 sm:[&>li:first-child]:pe-5 lg:[&>li:first-child]:pe-0'>
        {PORTEES.map((p, i) => {
          const s = requete.data.matieres[p.id]?.score_estime
          const gain = requete.data.matieres[p.id]?.diagnostic.gain
          return (
            <li key={p.id}>
              <p className='text-sm font-medium text-muted-foreground'>
                {p.libelle}
              </p>
              {s ? (
                <>
                  <p className='mt-1 flex flex-wrap items-baseline gap-x-2'>
                    <span className='font-manrope text-3xl font-bold tracking-tight'>
                      <NombreAnime
                        value={s.bareme}
                        decimales={1}
                        format={nombre}
                      />
                    </span>
                    <span className='text-sm font-medium text-muted-foreground'>
                      / {s.sur}
                    </span>
                    <NombreAnime
                      value={s.pourcentage}
                      format={(n) => `${n} %`}
                      className='ms-auto text-base font-semibold text-primary'
                    />
                  </p>
                  <BarreAnimee
                    valeur={s.pourcentage / 100}
                    delai={0.1 + i * 0.08}
                    className='mt-2'
                  />
                </>
              ) : (
                <p className='mt-1 text-sm text-pretty text-muted-foreground'>
                  Réponds à quelques questions pour obtenir une estimation.
                </p>
              )}
              {gain && <Gain valeur={gain.gain} />}
            </li>
          )
        })}
      </ul>
      <p className='mt-4 text-xs text-pretty text-muted-foreground'>
        Sur une épreuve de 20 questions de difficulté moyenne, au barème
        officiel.
      </p>
    </Section>
  )
}

function Gain({ valeur }: { valeur: number }) {
  const Icone = valeur > 0 ? TrendingUp : valeur < 0 ? TrendingDown : Minus
  return (
    <p
      className={cn(
        'mt-2 flex items-center gap-1.5 text-xs tabular-nums',
        valeur > 0
          ? 'text-juste-texte'
          : valeur < 0
            ? 'text-faux-texte'
            : 'text-muted-foreground'
      )}
    >
      <Icone className='size-3.5 shrink-0' aria-hidden />
      Gain entre diagnostics : {valeur > 0 ? '+' : ''}
      {String(valeur).replace('.', ',')} pts
    </p>
  )
}

/** What keeps going wrong: categories behind the wrong options chosen (diagnosed QCMs only). */
function ErreursFrequentes() {
  const requete = useProfilErreurs()
  const d = requete.data
  return (
    <Section
      titre='Erreurs fréquentes'
      id='erreurs-titre'
      action={
        d && d.nb_diagnostiquees > 0 ? (
          <span className='text-sm text-muted-foreground tabular-nums'>
            {pluriel(d.nb_diagnostiquees, 'erreur')} analysée
            {d.nb_diagnostiquees > 1 ? 's' : ''}
          </span>
        ) : undefined
      }
    >
      {requete.isPending ? (
        <Skeleton className='h-32 w-full' />
      ) : requete.isError ? (
        <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
      ) : !d || d.nb_diagnostiquees === 0 ? (
        <p className='text-sm text-pretty text-muted-foreground'>
          Quand tu choisis une mauvaise option, on analyse l'erreur probable.
          Les erreurs qui reviennent apparaîtront ici.
        </p>
      ) : (
        <Cascade as='ul' className='divide-y'>
          {d.categories.slice(0, 4).map((c, i) => (
            <Apparition
              as='li'
              key={c.categorie}
              className='space-y-1.5 py-3 first:pt-0 last:pb-0'
            >
              <div className='flex items-baseline justify-between gap-3 text-sm'>
                <span className='min-w-0 font-medium'>
                  {libelleCategorieErreur(c.categorie)}
                </span>
                <span className='shrink-0 text-muted-foreground tabular-nums'>
                  {pluriel(c.n, 'fois', 'fois')} ·{' '}
                  <span className='font-semibold text-indice-texte'>
                    {Math.round(c.part * 100)} %
                  </span>
                </span>
              </div>
              <BarreAnimee
                valeur={c.part}
                couleur='bg-indice'
                delai={0.15 + i * 0.06}
              />
              {c.chapitres.length > 0 && (
                <p className='text-xs text-pretty text-muted-foreground'>
                  Surtout en{' '}
                  <span className='text-foreground'>
                    {c.chapitres.map((ch) => ch.nom).join(', ')}
                  </span>
                </p>
              )}
              {c.exemples[0]?.erreur && (
                <p className='text-xs text-pretty text-muted-foreground'>
                  Dernière fois : « {c.exemples[0].erreur} »
                </p>
              )}
            </Apparition>
          ))}
        </Cascade>
      )}
    </Section>
  )
}

function Badges() {
  const requete = useBadges()
  const obtenus = requete.data?.filter((b) => b.obtenu).length ?? 0
  return (
    <Section
      titre='Badges'
      id='badges-titre'
      action={
        requete.data && (
          <span className='text-sm text-muted-foreground'>
            <NombreAnime
              value={obtenus}
              className='font-semibold text-foreground'
            />{' '}
            / <span className='tabular-nums'>{requete.data.length}</span> obtenu
            {obtenus > 1 ? 's' : ''}
          </span>
        )
      }
    >
      {requete.isPending ? (
        <Skeleton className='h-40 w-full' />
      ) : requete.isError ? (
        <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
      ) : requete.data.length === 0 ? (
        <p className='text-sm text-muted-foreground'>
          Aucun badge n'est encore proposé.
        </p>
      ) : (
        <Cascade
          as='ul'
          pas={0.03}
          className='grid grid-cols-2 gap-x-3 gap-y-6 sm:grid-cols-3 lg:grid-cols-4'
        >
          {requete.data.map((b) => (
            <CarteBadge key={b.code} badge={b} />
          ))}
        </Cascade>
      )}
    </Section>
  )
}

function CarteBadge({ badge: b }: { badge: BadgeEtat }) {
  const p = b.progression
  const ratio =
    p && p.cible ? Math.min(1, p.actuel / p.cible) : b.obtenu ? 1 : 0
  return (
    <Apparition as='li' className='flex flex-col items-center text-center'>
      <span
        className={cn(
          'relative grid size-14 place-items-center rounded-full',
          b.obtenu
            ? 'bg-primary text-primary-foreground'
            : 'border-[1.5px] border-dashed border-muted-foreground/40 text-muted-foreground'
        )}
      >
        <IconeBadge nom={b.icone} className='size-6' />
        <span
          className={cn(
            'absolute -end-0.5 -bottom-0.5 grid size-5 place-items-center rounded-full border-2 border-card',
            b.obtenu ? 'bg-juste text-card' : 'bg-muted text-muted-foreground'
          )}
          aria-hidden
        >
          {b.obtenu ? (
            <Check className='size-3' strokeWidth={3} />
          ) : (
            <Lock className='size-2.5' strokeWidth={2.5} />
          )}
        </span>
      </span>
      <span className='mt-2.5 text-sm font-semibold text-balance'>{b.nom}</span>
      <span className='mt-0.5 text-xs text-pretty text-muted-foreground'>
        {b.description}
      </span>
      {b.obtenu ? (
        <span className='mt-2 text-xs font-medium text-juste-texte'>
          {b.date ? `Obtenu le ${jourCourt(b.date)}` : 'Obtenu'}
        </span>
      ) : p ? (
        <span className='mt-2 w-full max-w-32'>
          <span
            className='block'
            role='progressbar'
            aria-label={`${b.nom} : ${p.actuel} sur ${p.cible}`}
            aria-valuemin={0}
            aria-valuemax={p.cible}
            aria-valuenow={Math.min(p.actuel, p.cible)}
          >
            <BarreAnimee valeur={ratio} delai={0.25} className='h-1.5' />
          </span>
          <span className='mt-1 block text-[11px] text-muted-foreground tabular-nums'>
            {Math.min(p.actuel, p.cible)} / {p.cible}
          </span>
        </span>
      ) : (
        <span className='mt-2 text-xs text-muted-foreground'>À débloquer</span>
      )}
    </Apparition>
  )
}
