import { useEffect, useId, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ArrowRight, Check, X } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { toast } from 'sonner'
import { api, messageErreur } from '@/lib/api'
import { LIBELLE_MATIERE, duree, pourcent, signe } from '@/lib/libelles'
import type { ReponseSession, SessionDetail } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { LogoSillage } from '@/components/marque/logo'
import { MathText } from '@/components/math-text'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import { EASE_SILLAGE } from '@/components/mouvement/reglages'
import { porteeDe } from '@/features/etudiant/libelles'
import { cleSession } from './api'
import { Bilan, ListeReponses } from './bilan'
import type { Cumul } from './lecteur'

export function FinSession({
  session,
  cumul,
}: {
  session: SessionDetail
  cumul: Cumul
}) {
  if (session.mode === 'concours_blanc')
    return <RapportConcours session={session} />
  if (session.mode === 'lecon' || session.mode === 'revision')
    return <EcranFin session={session} cumul={cumul} />
  return (
    <CadreFin titre={`Bilan · ${session.mode_libelle}`} retour='/'>
      <Bilan session={session} />
      {session.mode === 'diagnostic' && !session.abandonnee && (
        <AJuger session={session} />
      )}
    </CadreFin>
  )
}

function CadreFin({
  titre,
  retour,
  children,
}: {
  titre: string
  retour: '/' | '/concours-blancs'
  children: React.ReactNode
}) {
  return (
    <div className='min-h-svh bg-background'>
      <header className='sticky top-0 z-10 border-b bg-background'>
        <div className='mx-auto flex h-14 max-w-3xl items-center gap-2 px-4'>
          <Button asChild variant='ghost' size='icon' className='-ms-2'>
            <Link to={retour} aria-label='Fermer'>
              <X className='size-6' aria-hidden />
            </Link>
          </Button>
          <h1 className='min-w-0 flex-1 truncate font-manrope font-bold'>
            {titre}
          </h1>
          <LogoSillage className='size-6 shrink-0' />
        </div>
      </header>
      <main className='mx-auto max-w-3xl px-4 py-6'>{children}</main>
    </div>
  )
}

function tempsTotal(session: SessionDetail): number | null {
  const somme = session.reponses.reduce((s, r) => s + (r.temps_ms ?? 0), 0)
  if (somme > 0) return somme
  if (session.fin)
    return new Date(session.fin).getTime() - new Date(session.debut).getTime()
  return null
}

/** How long the session trail takes to draw before the numbers arrive (s). */
const DUREE_TRACE = 0.9

/** True once the trail has drawn (at once under reduced motion). */
function useTraceDessinee(actif: boolean) {
  const reduit = useReducedMotion()
  const [dessinee, setDessinee] = useState(!actif || reduit === true)
  useEffect(() => {
    if (dessinee) return
    const t = setTimeout(() => setDessinee(true), DUREE_TRACE * 1000 + 80)
    return () => clearTimeout(t)
  }, [dessinee])
  return dessinee
}

function EcranFin({
  session,
  cumul,
}: {
  session: SessionDetail
  cumul: Cumul
}) {
  const reponses = [...session.reponses].sort((a, b) => a.ordre - b.ordre)
  const justes = reponses.filter((r) => r.correcte === true).length
  const precision = reponses.length
    ? Math.round((justes / reponses.length) * 100)
    : 0
  const erreurs = reponses.filter((r) => r.correcte !== true)
  const xp = session.xp ?? cumul.xp
  const temps = tempsTotal(session)
  const revision = session.mode === 'revision'
  const test = !revision && session.nb_max >= 15
  const titre = revision
    ? 'Révision terminée'
    : test
      ? 'Test du chapitre terminé'
      : 'Séance terminée'
  const message =
    reponses.length === 0
      ? 'Aucune réponse enregistrée.'
      : precision === 100
        ? 'Aucune erreur sur cette séance.'
        : `${erreurs.length} question${erreurs.length > 1 ? 's' : ''} à revoir. Elle${erreurs.length > 1 ? 's' : ''} reviendr${erreurs.length > 1 ? 'ont' : 'a'} aussi en révision.`
  const vide = reponses.length === 0
  const pret = useTraceDessinee(!vide)
  const reduit = useReducedMotion() === true

  return (
    <CadreFin titre={revision ? 'Révisions' : 'Entraînement'} retour='/'>
      <section aria-labelledby='fin-titre'>
        <Apparition>
          <h2
            id='fin-titre'
            className='font-manrope text-2xl font-bold tracking-tight text-balance md:text-3xl'
          >
            {titre}
          </h2>
          <p className='mt-1 text-sm text-pretty text-muted-foreground'>
            {message}
          </p>
        </Apparition>

        {!vide && <TraceSession reponses={reponses} />}

        {vide ? (
          <p className='mt-5 rounded-xl border border-dashed p-4 text-sm text-muted-foreground'>
            Pas de chiffres pour cette séance : aucune question n'a été
            répondue.
          </p>
        ) : (
          <motion.dl
            aria-busy={!pret}
            initial={false}
            animate={pret ? { opacity: 1, y: 0 } : { opacity: 0, y: 8 }}
            transition={{ duration: 0.36, ease: EASE_SILLAGE }}
            className='mt-5 grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-4'
          >
            <Stat libelle='Précision'>
              <NombreAnime
                value={precision}
                actif={pret}
                format={(n) => `${n} %`}
              />
            </Stat>
            <Stat libelle='Bonnes réponses'>
              <NombreAnime value={justes} actif={pret} />
              <span className='text-base font-semibold text-muted-foreground'>
                {' '}
                / {reponses.length}
              </span>
            </Stat>
            <Stat libelle='Temps'>{duree(temps)}</Stat>
            <Stat
              libelle='XP'
              detail={
                cumul.bonus > 0 ? `dont ${cumul.bonus} de bonus` : undefined
              }
            >
              <span className='text-primary'>
                +<NombreAnime value={xp} actif={pret} duree={1} />
              </span>
            </Stat>
          </motion.dl>
        )}
        {(cumul.niveau != null || cumul.badges.length > 0) && pret && (
          <Apparition as='p' className='mt-3 text-sm text-muted-foreground'>
            {cumul.niveau != null && `Niveau ${cumul.niveau} atteint. `}
            {cumul.badges.length > 0 &&
              `Badge${cumul.badges.length > 1 ? 's' : ''} obtenu${cumul.badges.length > 1 ? 's' : ''} : ${cumul.badges.map((b) => b.nom).join(', ')}.`}
          </Apparition>
        )}
      </section>

      <Apparition
        delai={vide || reduit ? 0 : DUREE_TRACE + 0.2}
        className='mt-6 flex flex-col gap-2 sm:flex-row'
      >
        <Button asChild className='h-11 sm:px-6'>
          {!revision && session.chapitre ? (
            <Link
              to='/parcours/$matiere/$chapitre'
              params={{
                matiere: porteeDe(session.matiere),
                chapitre: session.chapitre,
              }}
            >
              Continuer le parcours
              <ArrowRight aria-hidden />
            </Link>
          ) : (
            <Link to='/'>
              Continuer
              <ArrowRight aria-hidden />
            </Link>
          )}
        </Button>
        {erreurs.length > 0 && (
          <Button
            variant='outline'
            className='h-11'
            onClick={() =>
              document
                .getElementById('erreurs-titre')
                ?.scrollIntoView({ block: 'start' })
            }
          >
            Revoir mes erreurs
          </Button>
        )}
      </Apparition>

      {erreurs.length > 0 && (
        <Apparition
          as='section'
          delai={reduit ? 0 : DUREE_TRACE + 0.3}
          aria-labelledby='erreurs-titre'
          className='mt-8 space-y-2'
        >
          <h2 id='erreurs-titre' className='scroll-mt-20 text-sm font-semibold'>
            Erreurs à revoir
          </h2>
          <ListeReponses reponses={erreurs} />
        </Apparition>
      )}
    </CadreFin>
  )
}

/** Smooth curve through the points (Catmull-Rom turned into cubic Béziers). */
function courbe(points: { x: number; y: number }[]): string {
  if (points.length < 2) return ''
  let d = `M${points[0].x} ${points[0].y}`
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[Math.max(i - 1, 0)]
    const p1 = points[i]
    const p2 = points[i + 1]
    const p3 = points[Math.min(i + 2, points.length - 1)]
    const c1x = p1.x + (p2.x - p0.x) / 6
    const c1y = p1.y + (p2.y - p0.y) / 6
    const c2x = p2.x - (p3.x - p1.x) / 6
    const c2y = p2.y - (p3.y - p1.y) / 6
    d += ` C${c1x.toFixed(1)} ${c1y.toFixed(1)}, ${c2x.toFixed(1)} ${c2y.toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`
  }
  return d
}

const LARGEUR = 320
const HAUTEUR = 76

/**
 * The session's own wake: it climbs on a right answer, dips on a wrong one, stays level on
 * « Je ne sais pas ». Drawn once, then the numbers arrive. The figures below carry the same
 * facts, so the drawing itself is hidden from screen readers.
 */
function TraceSession({ reponses }: { reponses: ReponseSession[] }) {
  const reduit = useReducedMotion() === true
  const id = `trace-session-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`
  const n = reponses.length
  const cumuls = [0]
  for (const r of reponses)
    cumuls.push(
      cumuls[cumuls.length - 1] +
        (r.correcte === true ? 1 : r.correcte === false ? -1 : 0)
    )
  const min = Math.min(...cumuls)
  const ecart = Math.max(Math.max(...cumuls) - min, 2)
  const points = cumuls.map((v, i) => ({
    x: 14 + (i * (LARGEUR - 28)) / n,
    y: HAUTEUR - 14 - ((v - min) / ecart) * (HAUTEUR - 30),
  }))
  const rayon = n <= 15 ? 4.5 : n <= 30 ? 3.5 : 2.5
  const tete = points[n]
  const presents = {
    juste: reponses.some((r) => r.correcte === true),
    faux: reponses.some((r) => r.correcte === false),
    sans: reponses.some((r) => r.correcte === null),
  }

  return (
    <Apparition className='mt-6'>
      <svg
        viewBox={`0 0 ${LARGEUR} ${HAUTEUR}`}
        className='block h-auto w-full max-w-xl overflow-visible text-primary'
        aria-hidden
        focusable='false'
      >
        <defs>
          <linearGradient
            id={id}
            gradientUnits='userSpaceOnUse'
            x1='14'
            x2={LARGEUR - 14}
            y1='0'
            y2='0'
          >
            <stop offset='0' stopColor='currentColor' stopOpacity='0.25' />
            <stop offset='1' stopColor='currentColor' stopOpacity='1' />
          </linearGradient>
        </defs>
        <motion.path
          d={courbe(points)}
          fill='none'
          stroke={`url(#${id})`}
          strokeWidth='3'
          strokeLinecap='round'
          initial={reduit ? false : { pathLength: 0 }}
          animate={{ pathLength: 1 }}
          transition={{ duration: DUREE_TRACE, ease: EASE_SILLAGE }}
        />
        {reponses.map((r, k) => {
          const p = points[k + 1]
          return (
            <motion.circle
              key={r.ordre}
              cx={p.x}
              cy={p.y}
              r={k === n - 1 ? rayon + 1.5 : rayon}
              strokeWidth='2'
              className={cn(
                'stroke-background',
                r.correcte === true && 'fill-juste',
                r.correcte === false && 'fill-faux',
                r.correcte === null && 'fill-muted-foreground'
              )}
              initial={reduit ? false : { opacity: 0, scale: 0.3 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{
                duration: 0.25,
                ease: EASE_SILLAGE,
                delay: DUREE_TRACE * ((k + 1) / n) * 0.85,
              }}
            />
          )
        })}
        {n > 0 && (
          <motion.circle
            cx={tete.x}
            cy={tete.y}
            r={rayon + 6}
            fill='none'
            stroke='currentColor'
            strokeWidth='1.5'
            initial={reduit ? false : { opacity: 0, scale: 0.6 }}
            animate={{ opacity: 0.5, scale: 1 }}
            transition={{ duration: 0.3, delay: DUREE_TRACE }}
          />
        )}
      </svg>
      <ul className='mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground'>
        {presents.juste && <Legende classe='bg-juste'>Juste</Legende>}
        {presents.faux && <Legende classe='bg-faux'>Faux</Legende>}
        {presents.sans && (
          <Legende classe='bg-muted-foreground'>Sans réponse</Legende>
        )}
      </ul>
    </Apparition>
  )
}

function Legende({
  classe,
  children,
}: {
  classe: string
  children: React.ReactNode
}) {
  return (
    <li className='flex items-center gap-1.5'>
      <span aria-hidden className={cn('size-2 rounded-full', classe)} />
      {children}
    </li>
  )
}

function Stat({
  libelle,
  detail,
  children,
}: {
  libelle: string
  detail?: string
  children: React.ReactNode
}) {
  return (
    <div className='bg-card p-3 sm:p-4'>
      <dt className='text-xs text-muted-foreground'>{libelle}</dt>
      <dd className='mt-0.5 font-manrope text-xl font-bold tabular-nums md:text-2xl'>
        {children}
      </dd>
      {detail && (
        <dd className='text-xs text-muted-foreground tabular-nums'>{detail}</dd>
      )}
    </div>
  )
}

function RapportConcours({ session }: { session: SessionDetail }) {
  const reponses = [...session.reponses].sort((a, b) => a.ordre - b.ordre)
  const justes = reponses.filter((r) => r.correcte === true).length
  const fausses = reponses.filter((r) => r.correcte === false).length
  const total = Math.max(session.nb_max, reponses.length)
  const sans = total - justes - fausses
  const c = session.classement
  const temps =
    session.fin != null
      ? new Date(session.fin).getTime() - new Date(session.debut).getTime()
      : null
  const libelleSujet = (session.sujet || '')
    .split('-')
    .slice(0, 2)
    .join(' ')
    .toUpperCase()

  return (
    <CadreFin
      titre={`Concours blanc${libelleSujet ? ` · ${libelleSujet}` : ''}`}
      retour='/concours-blancs'
    >
      <Cascade>
        <Apparition
          as='section'
          aria-labelledby='note-titre'
          className='rounded-xl border bg-card p-5 text-center sm:p-6'
        >
          <h2
            id='note-titre'
            className='text-sm font-medium text-balance text-muted-foreground'
          >
            Ta note au barème officiel
            {session.matiere &&
              ` · ${LIBELLE_MATIERE[session.matiere] ?? session.matiere}`}
          </h2>
          <p className='mt-2 font-manrope text-5xl font-bold tabular-nums'>
            {session.score_bareme != null ? (
              <NombreAnime
                value={session.score_bareme}
                format={signe}
                duree={1}
              />
            ) : (
              '—'
            )}
            <span className='ms-1 font-sans text-lg font-medium text-muted-foreground'>
              / {2 * total}
            </span>
          </p>
          <p className='mt-1 text-lg font-semibold text-primary tabular-nums'>
            {session.score != null ? (
              <NombreAnime value={session.score} format={pourcent} duree={1} />
            ) : (
              pourcent(session.score)
            )}
          </p>
          <p className='mt-3 flex flex-wrap justify-center gap-x-3 gap-y-1 text-sm text-muted-foreground tabular-nums'>
            <span className='flex items-center gap-1'>
              <Check className='size-4 text-juste' aria-hidden />
              {justes} juste{justes > 1 ? 's' : ''}
            </span>
            <span className='flex items-center gap-1'>
              <X className='size-4 text-faux' aria-hidden />
              {fausses} fausse{fausses > 1 ? 's' : ''}
            </span>
            <span>{sans} sans réponse</span>
            {temps != null && <span>{duree(temps)}</span>}
          </p>
          {session.xp != null && session.xp > 0 && (
            <p className='mt-2 text-sm text-muted-foreground tabular-nums'>
              +{session.xp} XP
            </p>
          )}
        </Apparition>

        <Apparition
          as='section'
          aria-label='Classement'
          className='mt-4 flex items-center gap-4 rounded-xl border bg-card p-4'
        >
          {c ? (
            <div className='min-w-0'>
              <p className='font-manrope text-lg font-bold tabular-nums'>
                <NombreAnime value={c.rang} depuis={c.sur} />
                <sup>{c.rang === 1 ? 'er' : 'e'}</sup> sur {c.sur}
              </p>
              <p className='text-sm text-pretty text-muted-foreground tabular-nums'>
                Meilleur score que {c.percentile} % des élèves sur ce sujet.
              </p>
            </div>
          ) : (
            <p className='text-sm text-muted-foreground'>
              Le classement sur ce sujet n'est pas encore disponible.
            </p>
          )}
        </Apparition>

        <AJuger session={session} />

        <Apparition
          as='section'
          aria-labelledby='correction-titre'
          className='mt-6 space-y-2'
        >
          <h2 id='correction-titre' className='text-sm font-semibold'>
            Correction question par question
          </h2>
          {reponses.length === 0 ? (
            <p className='text-sm text-muted-foreground'>
              Aucune réponse enregistrée.
            </p>
          ) : (
            <ListeReponses reponses={reponses} />
          )}
        </Apparition>

        <Apparition className='mt-6 flex flex-col gap-2 sm:flex-row sm:justify-end'>
          <Button asChild variant='outline' className='h-11'>
            <Link to='/'>Accueil</Link>
          </Button>
          <Button asChild className='h-11'>
            <Link to='/concours-blancs'>Autres concours blancs</Link>
          </Button>
        </Apparition>
      </Cascade>
    </CadreFin>
  )
}

/**
 * Réponses courtes symboliques d'un concours blanc ou d'un diagnostic : jamais jugées pendant l'épreuve
 * (la réponse attendue n'est pas montrée) ; l'élève se juge ici, une seule fois.
 */
function AJuger({ session }: { session: SessionDetail }) {
  const queryClient = useQueryClient()
  const enAttente = session.reponses.filter(
    (r) => r.auto_evaluee && r.correcte === null
  )
  const juger = useMutation({
    mutationFn: (v: { cle: string; correcte: boolean }) =>
      api.post(`/api/sessions/${session.id}/auto-evaluer/`, v),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: cleSession(String(session.id)),
      }),
    onError: (e) => toast.error(messageErreur(e)),
  })
  if (enAttente.length === 0) return null
  return (
    <Apparition
      as='section'
      aria-labelledby='a-juger-titre'
      className='mt-6 space-y-3'
    >
      <div>
        <h2 id='a-juger-titre' className='text-sm font-semibold'>
          À juger toi-même ({enAttente.length})
        </h2>
        <p className='mt-1 text-sm text-pretty text-muted-foreground'>
          Ces réponses ne se comparent pas automatiquement. Compare avec la
          réponse attendue ; ta note se met à jour.
        </p>
      </div>
      <ul className='space-y-3'>
        {enAttente.map((r) => (
          <li
            key={r.question.cle}
            className='space-y-3 rounded-xl border bg-card p-4'
          >
            <MathText
              texte={r.question.enonce}
              className='-my-1 overflow-x-auto py-1 text-sm'
            />
            <dl className='grid gap-1 text-sm sm:grid-cols-[auto_1fr] sm:gap-x-3'>
              <dt className='text-muted-foreground'>Ta réponse</dt>
              <dd className='min-w-0 break-words'>{r.reponse_donnee || '—'}</dd>
              <dt className='text-muted-foreground'>Réponse attendue</dt>
              <dd className='-my-1 min-w-0 overflow-x-auto py-1'>
                <MathText texte={r.question.reponse} />
              </dd>
            </dl>
            <div className='flex flex-wrap gap-2'>
              <Button
                variant='outline'
                className='h-11'
                disabled={juger.isPending}
                onClick={() =>
                  juger.mutate({ cle: r.question.cle, correcte: true })
                }
              >
                <Check className='text-juste' aria-hidden />
                J'avais juste
              </Button>
              <Button
                variant='outline'
                className='h-11'
                disabled={juger.isPending}
                onClick={() =>
                  juger.mutate({ cle: r.question.cle, correcte: false })
                }
              >
                <X className='text-faux' aria-hidden />
                J'avais faux
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </Apparition>
  )
}
