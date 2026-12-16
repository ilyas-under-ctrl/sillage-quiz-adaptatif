import { useCallback, useEffect, useRef, useState } from 'react'
import {
  type QueryClient,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { Link, useNavigate, useParams } from '@tanstack/react-router'
import { Check, CircleHelp, Info, Loader2, Timer, X } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { toast } from 'sonner'
import { api, messageErreur, statutHttp } from '@/lib/api'
import { LETTRES, chrono } from '@/lib/libelles'
import type {
  BadgeGagne,
  Gamification,
  QuestionCorrigee,
  QuestionPublique,
  ResultatReponse,
  Session,
  SessionDetail,
} from '@/lib/types'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/confirm-dialog'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { MathText } from '@/components/math-text'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import {
  DUREE,
  EASE_SILLAGE,
  PAS_CASCADE,
  RESSORT,
} from '@/components/mouvement/reglages'
import { TraceProgression } from '@/components/mouvement/trace-progression'
import { TransitionPhase } from '@/components/mouvement/transition-phase'
import {
  appliquerGamification,
  invaliderProgression,
} from '@/features/etudiant/api'
import { useEspaceEtudiant } from '@/features/etudiant/espace'
import { porteeDe } from '@/features/etudiant/libelles'
import { ReponseAttendue } from '@/features/questions/correction'
import { QuestionMeta, QuestionView } from '@/features/questions/question-view'
import {
  type Saisie,
  saisieComplete,
  valeurReponse,
} from '@/features/questions/saisie'
import { SaisieReponse } from '@/features/questions/saisie-reponse'
import { SignalerDialog } from '@/features/questions/signaler-dialog'
import { cleSession } from './api'
import { FinSession } from './fin'
import {
  type AvecSolution,
  CorrectionDetaillee,
  RetourErreur,
  IndicesTuteur,
  PourquoiTuteur,
} from './tuteur'

/** Answer result; `solution` is set only after answering, never during a concours blanc. */
type Resultat = ResultatReponse & AvecSolution

/** What the in-memory `gamification` blocks add up to during a session. */
export type Cumul = {
  xp: number
  bonus: number
  badges: BadgeGagne[]
  niveau: number | null
  serie: number | null
}

const CUMUL_VIDE: Cumul = {
  xp: 0,
  bonus: 0,
  badges: [],
  niveau: null,
  serie: null,
}

/** Full-screen player for every session mode (lesson feel; exam mode for concours blanc). */
export function LecteurQuiz() {
  useEspaceEtudiant()
  const { id } = useParams({ from: '/_authenticated/quiz/$id' })
  const [cumul, setCumul] = useState<Cumul>(CUMUL_VIDE)
  const requete = useQuery({
    queryKey: cleSession(id),
    queryFn: async () =>
      (await api.get<SessionDetail>(`/api/sessions/${id}/`)).data,
    refetchOnWindowFocus: false,
  })

  if (requete.isPending)
    return (
      <Cadre>
        <Chargement lignes={5} className='mt-8' />
      </Cadre>
    )
  if (requete.isError)
    return (
      <Cadre>
        <div className='mt-8'>
          {statutHttp(requete.error) === 404 ? (
            <Vide
              titre='Session introuvable'
              action={
                <Button asChild>
                  <Link to='/'>Retour à l'accueil</Link>
                </Button>
              }
            >
              Cette session n'existe pas ou ne t'appartient pas.
            </Vide>
          ) : (
            <Erreur
              erreur={requete.error}
              reessayer={() => requete.refetch()}
            />
          )}
        </div>
      </Cadre>
    )
  if (requete.data.termine)
    return <FinSession session={requete.data} cumul={cumul} />
  return (
    <Deroulement
      key={requete.data.id}
      session={requete.data}
      onGamification={(g) => setCumul((c) => cumuler(c, g))}
    />
  )
}

function cumuler(c: Cumul, g: Gamification): Cumul {
  return {
    xp: c.xp + g.xp_gagne,
    bonus: c.bonus + g.bonus_fin,
    badges: [...c.badges, ...g.nouveaux_badges],
    niveau: g.niveau_monte ? g.niveau : c.niveau,
    serie: g.serie,
  }
}

/** Minimal full-screen frame (loading / error). */
function Cadre({ children }: { children: React.ReactNode }) {
  return (
    <div className='min-h-svh bg-background'>
      <div className='mx-auto flex h-14 max-w-2xl items-center px-4'>
        <Button asChild variant='ghost' size='icon' className='-ms-2'>
          <Link to='/' aria-label="Fermer et revenir à l'accueil">
            <X className='size-6' aria-hidden />
          </Link>
        </Button>
      </div>
      <main className='mx-auto max-w-2xl px-4'>{children}</main>
    </div>
  )
}

const MODES_LECON = ['lecon', 'revision']

async function rafraichirSession(
  queryClient: QueryClient,
  id: string
): Promise<void> {
  invaliderProgression(queryClient)
  await queryClient.invalidateQueries({ queryKey: cleSession(id) })
}

function Deroulement({
  session,
  onGamification,
}: {
  session: SessionDetail
  onGamification: (g: Gamification) => void
}) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const id = String(session.id)
  const examen = session.mode === 'concours_blanc'
  const diagnostic = session.mode === 'diagnostic'
  // Mock exam and diagnostic are clean tests: no correction or tutor until the end.
  const sansCorrection = examen || diagnostic
  const lecon = MODES_LECON.includes(session.mode)
  const [quitter, setQuitter] = useState(false)
  const [xpSession, setXpSession] = useState(session.xp ?? 0)

  const abandonner = useMutation({
    mutationFn: async () =>
      (
        await api.post<Session & { gamification?: Gamification }>(
          `/api/sessions/${id}/abandonner/`
        )
      ).data,
    onSettled: async (donnees, erreur) => {
      // A handed-in concours blanc earns its end bonus here.
      if (donnees?.gamification)
        surGamificationRef.current(donnees.gamification)
      // 404: the session already ended (e.g. the last answer landed first).
      if (erreur && statutHttp(erreur) !== 404) return
      setQuitter(false)
      if (lecon) {
        invaliderProgression(queryClient)
        queryClient.removeQueries({ queryKey: cleSession(id) })
        if (session.chapitre)
          navigate({
            to: '/parcours/$matiere/$chapitre',
            params: {
              matiere: porteeDe(session.matiere),
              chapitre: session.chapitre,
            },
          })
        else navigate({ to: '/' })
        return
      }
      await rafraichirSession(queryClient, id)
    },
  })

  /** Move on: merge the next question, or refetch the finished session. */
  const suivante = useCallback(
    async (prochaine: Session | undefined) => {
      if (!prochaine || prochaine.termine) {
        await rafraichirSession(queryClient, id)
        return
      }
      queryClient.setQueryData<SessionDetail>(cleSession(id), (old) =>
        old ? { ...old, ...prochaine, reponses: old.reponses } : old
      )
    },
    [queryClient, id]
  )

  const surGamificationRef = useRef<(g: Gamification) => void>(() => {})
  const surGamification = useCallback(
    (g: Gamification) => {
      onGamification(g)
      appliquerGamification(queryClient, g)
      setXpSession(g.xp_session)
      if (g.objectif_vient_d_etre_atteint)
        toast.success('Objectif du jour atteint', {
          description: `${g.objectif} XP aujourd'hui · série de ${g.serie} jour${g.serie > 1 ? 's' : ''}.`,
        })
      if (g.niveau_monte) toast.success(`Niveau ${g.niveau} atteint`)
      for (const b of g.nouveaux_badges)
        toast.success(`Badge obtenu : ${b.nom}`, {
          description: 'Retrouve-le dans Progrès.',
        })
    },
    [onGamification, queryClient]
  )
  useEffect(() => {
    surGamificationRef.current = surGamification
  }, [surGamification])

  const question = session.question_courante

  return (
    <div className='flex min-h-svh flex-col bg-background'>
      <header className='sticky top-0 z-20 bg-background'>
        <div className='mx-auto flex h-16 max-w-2xl items-center gap-3 px-4'>
          <Button
            variant='ghost'
            size='icon'
            className='-ms-2 shrink-0'
            onClick={() => setQuitter(true)}
            aria-label={examen ? "Terminer l'épreuve" : 'Quitter'}
          >
            <X className='size-6' aria-hidden />
          </Button>
          <div className='flex min-w-0 flex-1 justify-center'>
            <TraceProgression
              value={session.nb_reponses}
              max={session.nb_max}
              label='Progression'
              valueText={`${session.nb_reponses} sur ${session.nb_max}`}
              className='w-full max-w-72'
            />
          </div>
          {examen ? (
            <Chrono
              session={session}
              onFini={() => {
                if (!abandonner.isPending) abandonner.mutate()
              }}
            />
          ) : diagnostic ? null : (
            <span
              className='flex shrink-0 items-baseline gap-1 rounded-full bg-muted px-2.5 py-1 text-sm font-semibold tabular-nums'
              aria-label={`${xpSession} XP gagnés dans cette session`}
            >
              <NombreAnime value={xpSession} depuis={xpSession} duree={0.6} />
              <span className='text-xs font-medium text-muted-foreground'>
                XP
              </span>
            </span>
          )}
        </div>
      </header>

      {!examen && !lecon && <Bareme />}
      {diagnostic && session.nb_reponses === 0 && (
        <p className='mx-auto max-w-2xl px-4 text-xs text-muted-foreground'>
          Test sans correction ni aide : tu verras ton résultat et la correction
          à la fin.
        </p>
      )}
      {session.degrade && (
        <p className='mx-auto max-w-2xl px-4 text-xs text-muted-foreground'>
          Moteur adaptatif indisponible : questions tirées au hasard pour le
          moment.
        </p>
      )}

      {question ? (
        <EtapeQuestion
          key={question.cle}
          sessionId={id}
          question={question}
          numero={session.nb_reponses + 1}
          total={session.nb_max}
          examen={sansCorrection}
          onSuivante={suivante}
          onGamification={surGamification}
        />
      ) : (
        <main className='mx-auto w-full max-w-2xl px-4 pt-6'>
          <Erreur
            erreur={new Error('Aucune question en cours.')}
            reessayer={() =>
              queryClient.invalidateQueries({ queryKey: cleSession(id) })
            }
          />
        </main>
      )}

      <ConfirmDialog
        open={quitter}
        onOpenChange={setQuitter}
        title={
          examen
            ? "Terminer l'épreuve maintenant ?"
            : lecon
              ? 'Quitter la leçon ?'
              : 'Arrêter la session ?'
        }
        desc={
          <>
            {examen
              ? 'Les questions sans réponse compteront 0. Tu verras ensuite ta note et la correction.'
              : lecon
                ? 'Tes réponses sont gardées, mais la leçon ne sera pas comptée comme terminée.'
                : diagnostic
                  ? 'Un test interrompu ne compte pas : tu pourras le recommencer.'
                  : 'La session s’arrête ici. Les réponses déjà données comptent dans ton bilan.'}
            {abandonner.isError && statutHttp(abandonner.error) !== 404 && (
              <span role='alert' className='mt-2 block text-destructive'>
                {messageErreur(abandonner.error)}
              </span>
            )}
          </>
        }
        confirmText={
          abandonner.isPending ? (
            <Loader2 className='animate-spin' />
          ) : examen ? (
            'Terminer'
          ) : (
            'Quitter'
          )
        }
        cancelBtnText={examen ? "Continuer l'épreuve" : 'Continuer'}
        destructive={!examen}
        isLoading={abandonner.isPending}
        handleConfirm={() => abandonner.mutate()}
        className='sm:max-w-md'
      />
    </div>
  )
}

/** Countdown from the server start time, so a reload does not reset it. */
function Chrono({ session, onFini }: { session: Session; onFini: () => void }) {
  const limite =
    new Date(session.debut).getTime() + (session.duree_minutes ?? 0) * 60_000
  const [maintenant, setMaintenant] = useState(() => Date.now())
  const fini = useRef(false)
  const restant = Math.max(0, Math.round((limite - maintenant) / 1000))

  useEffect(() => {
    const t = setInterval(() => setMaintenant(Date.now()), 1000)
    return () => clearInterval(t)
  }, [])

  useEffect(() => {
    if (!session.duree_minutes || restant > 0 || fini.current) return
    fini.current = true
    toast.info('Temps écoulé. Voici ton bilan.')
    onFini()
  }, [restant, session.duree_minutes, onFini])

  if (!session.duree_minutes) return null
  const urgent = restant <= 5 * 60
  const heures = Math.floor(restant / 3600)
  return (
    <span
      role='timer'
      aria-label={`Temps restant : ${Math.floor(restant / 60)} minutes`}
      className={cn(
        'flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-sm font-semibold tabular-nums',
        urgent ? 'bg-faux-surface text-faux-texte' : 'bg-muted'
      )}
    >
      <Timer className='size-4' aria-hidden />
      {heures > 0
        ? `${heures}:${chrono(restant % 3600).padStart(5, '0')}`
        : chrono(restant)}
    </span>
  )
}

const CLE_BAREME_VU = 'kdd.bareme-vu'

function lireBaremeVu(): boolean {
  try {
    return localStorage.getItem(CLE_BAREME_VU) === '1'
  } catch {
    return false
  }
}

/** Scoring rule for the measurement modes, shown until dismissed once. */
function Bareme() {
  const [vu, setVu] = useState(lireBaremeVu)
  if (vu) return null
  return (
    <Apparition className='mx-auto mb-2 w-full max-w-2xl px-4'>
      <div className='flex items-start gap-3 rounded-xl border bg-card p-3 text-sm'>
        <Info
          className='mt-0.5 size-4 shrink-0 text-muted-foreground'
          aria-hidden
        />
        <p className='flex-1'>
          Barème du concours : <strong className='tabular-nums'>+2</strong> par
          bonne réponse, <strong className='tabular-nums'>−1</strong> par
          réponse fausse, <strong className='tabular-nums'>0</strong> pour « Je
          ne sais pas ».
        </p>
        <Button
          variant='ghost'
          size='icon'
          className='-my-2 -me-2 shrink-0'
          aria-label="J'ai compris"
          onClick={() => {
            setVu(true)
            try {
              localStorage.setItem(CLE_BAREME_VU, '1')
            } catch {
              // ignoré
            }
          }}
        >
          <X />
        </Button>
      </div>
    </Apparition>
  )
}

type Phase =
  | { etape: 'question' }
  | { etape: 'auto'; resultat: Resultat }
  | { etape: 'correction'; resultat: Resultat }

function EtapeQuestion({
  sessionId,
  question,
  numero,
  total,
  examen,
  onSuivante,
  onGamification,
}: {
  sessionId: string
  question: QuestionPublique
  numero: number
  total: number
  examen: boolean
  onSuivante: (s: Session | undefined) => Promise<void>
  onGamification: (g: Gamification) => void
}) {
  const [saisie, setSaisie] = useState<Saisie>(null)
  const [phase, setPhase] = useState<Phase>({ etape: 'question' })
  const [passage, setPassage] = useState(false)
  const debut = useRef(0)
  const tempsMs = useRef<number | undefined>(undefined)
  useEffect(() => {
    debut.current = Date.now()
  }, [])

  const repondre = useMutation({
    mutationFn: async ({
      valeur,
      autoEvaluation,
    }: {
      valeur: string
      autoEvaluation?: boolean
    }) =>
      (
        await api.post<Resultat>(`/api/sessions/${sessionId}/repondre/`, {
          cle: question.cle,
          reponse: valeur,
          temps_ms: tempsMs.current,
          ...(autoEvaluation === undefined
            ? {}
            : { auto_evaluation: autoEvaluation }),
        })
      ).data,
    onSuccess: async (resultat) => {
      if (resultat.gamification) onGamification(resultat.gamification)
      if (resultat.auto_evaluation_requise) {
        setPhase({ etape: 'auto', resultat })
        return
      }
      if (examen) {
        // Exam: no correction during the paper, straight to the next question.
        setPassage(true)
        try {
          await onSuivante(resultat.session)
        } finally {
          setPassage(false)
        }
        return
      }
      setPhase({ etape: 'correction', resultat })
    },
  })

  const { mutate: envoyer, isPending: envoiEnCours } = repondre
  const valider = useCallback(
    (forcee?: Saisie) => {
      const s = forcee === undefined ? saisie : forcee
      const valeur = valeurReponse(s)
      if (valeur === null || envoiEnCours) return
      tempsMs.current = Date.now() - debut.current
      envoyer({ valeur })
    },
    [saisie, envoyer, envoiEnCours]
  )

  const continuer = useCallback(async () => {
    if (phase.etape !== 'correction' || passage) return
    setPassage(true)
    try {
      await onSuivante(phase.resultat.session)
    } finally {
      setPassage(false)
    }
  }, [phase, passage, onSuivante])

  // Enter validates the answer, then continues after the correction.
  useEffect(() => {
    const surTouche = (e: KeyboardEvent) => {
      if (e.key !== 'Enter' || e.defaultPrevented) return
      const cible = e.target as HTMLElement | null
      if (
        cible?.closest(
          'textarea, select, [role="dialog"], [role="alertdialog"]'
        ) ||
        document.querySelector('[role="dialog"], [role="alertdialog"]')
      )
        return
      if (
        cible?.closest('button, a') &&
        cible.closest('[role="radio"]') == null
      )
        return
      e.preventDefault()
      if (phase.etape === 'question') valider()
      else if (phase.etape === 'correction') void continuer()
    }
    document.addEventListener('keydown', surTouche)
    return () => document.removeEventListener('keydown', surTouche)
  }, [phase, valider, continuer])

  const corrigee =
    phase.etape !== 'question' ? phase.resultat.question : undefined

  return (
    <>
      <main className='mx-auto w-full max-w-2xl flex-1 px-4 pt-2 pb-6'>
        <Apparition
          as='article'
          className='relative space-y-5'
          aria-label={`Question ${numero} sur ${total}`}
        >
          <div className='space-y-4 rounded-2xl border bg-card p-4 shadow-xs sm:p-6'>
            <div className='flex items-center justify-between gap-3'>
              <QuestionMeta question={question} />
              <span className='shrink-0 text-xs font-medium text-muted-foreground tabular-nums'>
                {examen
                  ? `${Math.min(numero, total)} / ${total}`
                  : `Question ${numero}`}
              </span>
            </div>

            <QuestionView question={question} soigne />
          </div>

          <TransitionPhase
            phase={phase.etape}
            className='space-y-5'
            mode='popLayout'
          >
            {phase.etape === 'question' && (
              <>
                <form
                  onSubmit={(e) => {
                    e.preventDefault()
                    valider()
                  }}
                >
                  <SaisieReponse
                    question={question}
                    saisie={saisie}
                    onChange={setSaisie}
                    disabled={repondre.isPending || passage}
                    grand
                    sansNsp
                  />
                  {saisie?.type === 'nsp' && (
                    <p className='mt-3 flex items-center gap-2 text-sm text-muted-foreground'>
                      <CircleHelp className='size-4' aria-hidden />« Je ne sais
                      pas » sélectionné.
                    </p>
                  )}
                </form>
                {!examen && (
                  <IndicesTuteur
                    sessionId={sessionId}
                    cle={question.cle}
                    desactive={repondre.isPending || passage}
                  />
                )}
              </>
            )}

            {corrigee && phase.etape === 'correction' && (
              <Cascade className='space-y-5' delai={0.12}>
                {corrigee.type === 'qcm' ? (
                  <OptionsCorrigeesAnimees
                    question={corrigee}
                    choisie={choixQcm(valeurReponse(saisie))}
                  />
                ) : (
                  valeurReponse(saisie) && (
                    <Apparition as='p' className='text-sm'>
                      <span className='text-muted-foreground'>
                        Ta réponse :{' '}
                      </span>
                      <span className='font-mono break-all'>
                        {valeurReponse(saisie)}
                      </span>
                    </Apparition>
                  )
                )}
                {!examen && (
                  <>
                    <RetourErreur diagnostic={phase.resultat.diagnostic} />
                    <CorrectionDetaillee solution={phase.resultat.solution} />
                    <PourquoiTuteur
                      sessionId={sessionId}
                      cle={question.cle}
                      correcte={phase.resultat.correcte}
                      nsp={saisie?.type === 'nsp'}
                    />
                  </>
                )}
              </Cascade>
            )}
          </TransitionPhase>
        </Apparition>
      </main>

      <div className='sticky bottom-0 z-10'>
        {phase.etape === 'question' && (
          <div className='border-t bg-background pb-[env(safe-area-inset-bottom)]'>
            {repondre.isError && (
              <p
                role='alert'
                className='mx-auto max-w-2xl px-4 pt-3 text-sm text-destructive'
              >
                {messageErreur(repondre.error)}
              </p>
            )}
            <div className='mx-auto grid max-w-2xl grid-cols-[auto_1fr] gap-3 p-4 sm:grid-cols-[auto_auto] sm:justify-between'>
              <Button
                variant='outline'
                className='h-12 px-4'
                disabled={repondre.isPending || passage}
                onClick={() => {
                  setSaisie({ type: 'nsp' })
                  valider({ type: 'nsp' })
                }}
              >
                Je ne sais pas
              </Button>
              <Button
                className='h-12 text-base font-semibold sm:min-w-44'
                disabled={
                  !saisieComplete(saisie) || repondre.isPending || passage
                }
                onClick={() => valider()}
              >
                {(repondre.isPending || passage) && (
                  <Loader2 className='animate-spin' />
                )}
                {examen ? 'Valider' : 'Vérifier'}
              </Button>
            </div>
          </div>
        )}

        {phase.etape === 'auto' && (
          <FeuilleAuto
            question={phase.resultat.question}
            reponse={valeurReponse(saisie) ?? ''}
            enCours={repondre.isPending}
            erreur={repondre.isError ? messageErreur(repondre.error) : null}
            onJuger={(juste) =>
              repondre.mutate({
                valeur: valeurReponse(saisie) ?? '',
                autoEvaluation: juste,
              })
            }
          />
        )}

        {phase.etape === 'correction' && (
          <FeuilleCorrection
            resultat={phase.resultat}
            nsp={saisie?.type === 'nsp'}
            passage={passage}
            onContinuer={continuer}
            cle={question.cle}
          />
        )}
      </div>
    </>
  )
}

function choixQcm(valeur: string | null): number | null {
  if (valeur === null || valeur === '' || Number.isNaN(Number(valeur)))
    return null
  return Number(valeur)
}

function texteReponse(q: QuestionCorrigee): string {
  if (q.type === 'qcm' && q.bonne_reponse != null)
    return `${LETTRES[q.bonne_reponse]}. ${q.options[q.bonne_reponse] ?? ''}`
  return (
    q.reponse ||
    (q.reponse_numerique != null ? String(q.reponse_numerique) : '')
  )
}

/** Shared slide-up for the bottom sheets: the result rises from below (DESIGN.md). */
const MONTEE_FEUILLE = {
  initial: { y: '100%' },
  animate: { y: 0, transition: { ...RESSORT, stiffness: 360 } },
} as const

/** Each corrected card tilts back into place; it never fades, so the options stay readable. */
const variantesCarte = {
  cache: { rotateX: -16 },
  visible: {
    rotateX: 0,
    transition: { duration: DUREE.phase, ease: EASE_SILLAGE },
  },
} as const

/** The verdict labels slide in once the cards have taken their colours. */
const variantesEtiquette = {
  cache: { opacity: 0, x: -6 },
  visible: {
    opacity: 1,
    x: 0,
    transition: { duration: DUREE.micro, ease: EASE_SILLAGE },
  },
} as const

/**
 * Corrected QCM options, laid out like the answer cards so the correction
 * happens in place (the answer form cross-fades out underneath): each card
 * turns over slightly, sage for the right one, terracotta for a wrong pick, and
 * the « Bonne réponse » / « Ton choix » labels slide in.
 */
function OptionsCorrigeesAnimees({
  question,
  choisie,
}: {
  question: QuestionCorrigee
  choisie: number | null
}) {
  return (
    <motion.ul
      className='grid gap-2.5'
      aria-label='Propositions corrigées'
      variants={{
        cache: {},
        visible: { transition: { staggerChildren: PAS_CASCADE } },
      }}
    >
      {question.options.map((option, i) => {
        const bonne = question.bonne_reponse === i
        const fausseChoisie = choisie === i && !bonne
        return (
          <motion.li
            key={i}
            style={{ transformPerspective: 900, originY: 0.5 }}
            variants={variantesCarte}
            className={cn(
              'flex min-h-14 items-start gap-3 rounded-xl border-2 px-4 py-3 text-base',
              bonne && 'border-juste bg-juste-surface',
              fausseChoisie && 'border-faux bg-faux-surface',
              !bonne && !fausseChoisie && 'text-muted-foreground'
            )}
          >
            <span
              className={cn(
                'flex size-8 shrink-0 items-center justify-center rounded-lg border-2 text-sm font-semibold',
                bonne && 'border-juste bg-juste-texte text-background',
                fausseChoisie && 'border-faux bg-faux-texte text-background'
              )}
              aria-hidden
            >
              {LETTRES[i]}
            </span>
            <MathText
              texte={option}
              as='span'
              className='-my-1 min-w-0 flex-1 self-center overflow-x-auto py-1'
            />
            {bonne && (
              <motion.span
                variants={variantesEtiquette}
                className='flex shrink-0 items-center gap-1 self-center text-xs font-semibold text-juste-texte'
              >
                <Check className='size-3.5' strokeWidth={3} aria-hidden />
                Bonne réponse
              </motion.span>
            )}
            {fausseChoisie && (
              <motion.span
                variants={variantesEtiquette}
                className='flex shrink-0 items-center gap-1 self-center text-xs font-semibold text-faux-texte'
              >
                <X className='size-3.5' strokeWidth={3} aria-hidden />
                Ton choix
              </motion.span>
            )}
            {choisie === i && bonne && (
              <span className='sr-only'>(ton choix)</span>
            )}
          </motion.li>
        )
      })}
    </motion.ul>
  )
}

/** Verdict glyph: the disc settles in, then the check or cross draws itself. */
function IconeVerdict({ juste }: { juste: boolean }) {
  const reduit = useReducedMotion() === true
  const trait = {
    initial: reduit ? false : { pathLength: 0 },
    animate: { pathLength: 1 },
  } as const
  return (
    <motion.span
      aria-hidden
      initial={{ scale: 0.6, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      transition={{ ...RESSORT, delay: 0.08 }}
      className={cn(
        'grid size-10 shrink-0 place-items-center rounded-full text-background',
        juste ? 'bg-juste' : 'bg-faux'
      )}
    >
      <svg
        viewBox='0 0 24 24'
        className='size-6'
        fill='none'
        stroke='currentColor'
        strokeWidth={3}
        strokeLinecap='round'
        strokeLinejoin='round'
      >
        {juste ? (
          <motion.path
            d='M5 12.5l4.5 4.5L19 7.5'
            {...trait}
            transition={{ duration: 0.3, ease: EASE_SILLAGE, delay: 0.2 }}
          />
        ) : (
          <>
            <motion.path
              d='M7 7l10 10'
              {...trait}
              transition={{ duration: 0.2, ease: EASE_SILLAGE, delay: 0.2 }}
            />
            <motion.path
              d='M17 7L7 17'
              {...trait}
              transition={{ duration: 0.2, ease: EASE_SILLAGE, delay: 0.32 }}
            />
          </>
        )}
      </svg>
    </motion.span>
  )
}

function FeuilleCorrection({
  resultat,
  nsp,
  passage,
  onContinuer,
  cle,
}: {
  resultat: Resultat
  nsp: boolean
  passage: boolean
  onContinuer: () => void
  cle: string
}) {
  const juste = resultat.correcte === true
  const q = resultat.question
  const reponse = texteReponse(q)
  const xp = resultat.gamification?.xp_gagne ?? 0
  const bonus = resultat.gamification?.bonus_fin ?? 0
  const titre = juste
    ? 'Bonne réponse'
    : nsp
      ? 'Voici la réponse'
      : 'Pas tout à fait'
  const details =
    (!juste && !!reponse) || !!q.explication || !!resultat.message || bonus > 0

  return (
    <motion.section
      {...MONTEE_FEUILLE}
      aria-label='Correction'
      aria-live='polite'
      className={cn(
        'border-t-2 pb-[env(safe-area-inset-bottom)]',
        juste ? 'border-juste bg-juste-surface' : 'border-faux bg-faux-surface'
      )}
    >
      <Cascade className='mx-auto max-w-2xl space-y-3 p-4' delai={0.12}>
        <Apparition className='flex items-center gap-3'>
          <IconeVerdict juste={juste} />
          <h2
            className={cn(
              'min-w-0 flex-1 font-manrope text-lg font-bold text-balance',
              juste ? 'text-juste-texte' : 'text-faux-texte'
            )}
          >
            {titre}
          </h2>
          {xp > 0 && (
            <span className='flex shrink-0 items-baseline gap-1 rounded-full bg-background px-2.5 py-1 text-sm font-semibold tabular-nums'>
              <span>
                +<NombreAnime value={xp} duree={0.7} />
              </span>
              <span className='text-xs font-medium text-muted-foreground'>
                XP
              </span>
            </span>
          )}
        </Apparition>

        {details && (
          <Apparition className='max-h-[38svh] space-y-2 overflow-x-auto overflow-y-auto text-sm text-pretty'>
            {!juste && reponse && (
              <div>
                <span className='font-semibold'>Réponse correcte : </span>
                <MathText texte={reponse} as='span' />
                {q.type !== 'qcm' && q.unite && (
                  <MathText
                    texte={` ${q.unite}`}
                    as='span'
                    className='text-muted-foreground'
                  />
                )}
              </div>
            )}
            {q.explication && (
              <div>
                <span className='font-semibold'>Explication : </span>
                <MathText texte={q.explication} as='span' />
              </div>
            )}
            {resultat.message && !q.explication && (
              <p className='text-muted-foreground'>{resultat.message}</p>
            )}
            {bonus > 0 && (
              <p className='text-muted-foreground tabular-nums'>
                Bonus de fin : +{bonus} XP
              </p>
            )}
          </Apparition>
        )}

        <Apparition className='flex flex-col-reverse gap-2 sm:flex-row sm:items-center sm:justify-between'>
          <SignalerDialog cle={cle} />
          <Button
            autoFocus
            onClick={onContinuer}
            disabled={passage}
            className='h-12 text-base font-semibold sm:min-w-44'
          >
            {passage && <Loader2 className='animate-spin' />}
            {resultat.session?.termine ? 'Voir le bilan' : 'Continuer'}
          </Button>
        </Apparition>
      </Cascade>
    </motion.section>
  )
}

function FeuilleAuto({
  question,
  reponse,
  enCours,
  erreur,
  onJuger,
}: {
  question: QuestionCorrigee
  reponse: string
  enCours: boolean
  erreur: string | null
  onJuger: (juste: boolean) => void
}) {
  return (
    <motion.section
      {...MONTEE_FEUILLE}
      aria-label='Auto-évaluation'
      className='border-t-2 border-primary bg-background pb-[env(safe-area-inset-bottom)]'
    >
      <Cascade className='mx-auto max-w-2xl space-y-3 p-4' delai={0.1}>
        <Apparition>
          <h2 className='font-manrope text-lg font-bold text-balance'>
            Compare avec la réponse attendue
          </h2>
          <p className='mt-1 text-sm text-pretty text-muted-foreground'>
            Cette réponse ne peut pas être corrigée automatiquement. Juge-toi
            honnêtement.
          </p>
        </Apparition>
        <Apparition as='p' className='text-sm'>
          <span className='text-muted-foreground'>Ta réponse : </span>
          <span className='font-mono break-all'>{reponse}</span>
        </Apparition>
        <Apparition className='overflow-x-auto'>
          <ReponseAttendue question={question} />
        </Apparition>
        {erreur && (
          <p role='alert' className='text-sm text-destructive'>
            {erreur}
          </p>
        )}
        <Apparition className='grid grid-cols-2 gap-2'>
          <Button
            variant='outline'
            className='h-12'
            disabled={enCours}
            onClick={() => onJuger(false)}
          >
            <X aria-hidden className='text-faux' />
            J'avais faux
          </Button>
          <Button
            className='h-12'
            disabled={enCours}
            onClick={() => onJuger(true)}
          >
            {enCours ? (
              <Loader2 className='animate-spin' />
            ) : (
              <Check aria-hidden />
            )}
            J'avais juste
          </Button>
        </Apparition>
      </Cascade>
    </motion.section>
  )
}
