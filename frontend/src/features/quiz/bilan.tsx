import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import {
  Check,
  ChevronDown,
  CircleHelp,
  LayoutDashboard,
  Loader2,
  PlayCircle,
  X,
} from 'lucide-react'
import { api, messageErreur } from '@/lib/api'
import {
  LIBELLE_RETOUR,
  duree,
  incertitude,
  libelleNiveau,
  niveau,
  pourcent,
  signe,
} from '@/lib/libelles'
import type {
  ReponseSession,
  RetourAdaptation,
  SessionDetail,
} from '@/lib/types'
import { cn } from '@/lib/utils'
import { useMoi } from '@/hooks/use-moi'
import { Button } from '@/components/ui/button'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { MathText } from '@/components/math-text'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import { Correction } from '@/features/questions/correction'
import { BarreNiveau, NiveauLisible } from '@/features/tableau-de-bord/niveau'
import { cleSession } from './api'
import { type AvecSolution, CorrectionDetaillee, RetourErreur } from './tuteur'

const RETOURS: RetourAdaptation[] = ['trop_facile', 'adapte', 'trop_difficile']

export function Bilan({ session }: { session: SessionDetail }) {
  const reponses = [...session.reponses].sort((a, b) => a.ordre - b.ordre)
  const justes = reponses.filter((r) => r.correcte === true).length
  const fausses = reponses.filter((r) => r.correcte === false).length
  const sans = reponses.length - justes - fausses
  const { data: moi } = useMoi()
  // An abandoned diagnostic is not a measure: no level, no correction (the form is redone).
  const diagnosticInterrompu =
    session.mode === 'diagnostic' && session.abandonnee === true

  return (
    <Cascade className='space-y-6'>
      <Apparition
        as='section'
        aria-labelledby='bilan-titre'
        className='rounded-xl border bg-card p-5'
      >
        <h2
          id='bilan-titre'
          className='mb-4 font-manrope text-lg font-bold text-balance'
        >
          Bilan du quiz
        </h2>
        {reponses.length === 0 ? (
          <p className='text-sm text-muted-foreground'>
            Aucune réponse enregistrée pour cette session.
          </p>
        ) : diagnosticInterrompu ? (
          <p className='text-sm text-pretty text-muted-foreground'>
            Diagnostic interrompu : il ne compte pas et sa correction reste
            cachée. Tu peux le recommencer.
          </p>
        ) : (
          <div className='grid gap-6 sm:grid-cols-3'>
            <div>
              <div className='text-xs text-muted-foreground'>Score</div>
              <div className='font-manrope text-3xl font-bold'>
                {session.score != null ? (
                  <NombreAnime value={session.score} format={pourcent} />
                ) : (
                  pourcent(session.score)
                )}
              </div>
              <div className='text-xs text-muted-foreground tabular-nums'>
                {justes} juste{justes > 1 ? 's' : ''} · {fausses} fausse
                {fausses > 1 ? 's' : ''} · {sans} sans réponse
              </div>
            </div>
            <div>
              <div className='text-xs text-muted-foreground'>
                Barème (+2 / −1 / 0)
              </div>
              <div className='font-manrope text-3xl font-bold tabular-nums'>
                {session.score_bareme != null ? (
                  <NombreAnime value={session.score_bareme} format={signe} />
                ) : (
                  '—'
                )}
                <span className='ms-1 font-sans text-sm font-normal text-muted-foreground'>
                  / {2 * reponses.length}
                </span>
              </div>
            </div>
            <div>
              <div className='mb-1 text-xs text-muted-foreground'>
                Niveau estimé
              </div>
              {session.theta != null ? (
                moi?.peut_valider ? (
                  <NiveauLisible
                    theta={session.theta}
                    se={session.se}
                    taille='petit'
                  />
                ) : (
                  <NiveauEleve theta={session.theta} se={session.se} />
                )
              ) : (
                <span className='text-sm text-muted-foreground'>—</span>
              )}
            </div>
          </div>
        )}
      </Apparition>

      {reponses.length > 0 && !diagnosticInterrompu && (
        <Apparition>
          <RetourAdaptatif session={session} />
        </Apparition>
      )}

      {reponses.length > 0 && !diagnosticInterrompu && (
        <Apparition
          as='section'
          aria-labelledby='bilan-reponses'
          className='space-y-2'
        >
          <h2
            id='bilan-reponses'
            className='text-sm font-medium text-muted-foreground'
          >
            Tes réponses
          </h2>
          <ListeReponses reponses={reponses} />
        </Apparition>
      )}

      <Apparition className='flex flex-col gap-2 sm:flex-row sm:justify-end'>
        <Button asChild variant='outline'>
          <Link to='/progres'>
            <LayoutDashboard aria-hidden />
            Mes progrès
          </Link>
        </Button>
        <Button asChild>
          <Link to='/quiz/nouveau'>
            <PlayCircle aria-hidden />
            Nouveau quiz
          </Link>
        </Button>
      </Apparition>
    </Cascade>
  )
}

/** Answer rows, cascading in; shorter steps on long sessions so the list never drags. */
export function ListeReponses({
  reponses,
}: {
  reponses: (ReponseSession & AvecSolution)[]
}) {
  return (
    <Cascade
      as='ol'
      pas={reponses.length > 12 ? 0.025 : 0.04}
      className='divide-y rounded-xl border bg-card'
    >
      {reponses.map((r) => (
        <LigneReponse key={r.ordre} reponse={r} />
      ))}
    </Cascade>
  )
}

/** Student view of the level: 0–100 points and a band, never the raw θ (kept for staff). */
function NiveauEleve({ theta, se }: { theta: number; se: number | null }) {
  const points = niveau(theta)
  return (
    <div>
      <div className='flex items-baseline gap-2'>
        <NombreAnime value={points} className='text-xl font-semibold' />
        <span className='text-sm text-muted-foreground'>/ 100</span>
        <span className='ms-1 text-sm font-medium'>
          {libelleNiveau(points)}
        </span>
      </div>
      {se != null && (
        <div className='mt-1 text-xs text-muted-foreground tabular-nums'>
          Estimation à ± {incertitude(se)} points près
        </div>
      )}
      <BarreNiveau valeur={points} className='mt-2' />
    </div>
  )
}

function RetourAdaptatif({ session }: { session: SessionDetail }) {
  const queryClient = useQueryClient()
  const envoi = useMutation({
    mutationFn: (niveau: RetourAdaptation) =>
      api.post(`/api/sessions/${session.id}/retour/`, { niveau }),
    onSuccess: (_r, niveau) => {
      queryClient.setQueryData<SessionDetail>(
        cleSession(String(session.id)),
        (old) => (old ? { ...old, retour_adaptation: niveau } : old)
      )
    },
  })
  const choisi = envoi.isPending ? envoi.variables : session.retour_adaptation

  return (
    <section aria-labelledby='retour-titre' className='space-y-2'>
      <h2 id='retour-titre' className='text-sm font-medium'>
        Les questions étaient…
      </h2>
      <div
        role='group'
        aria-labelledby='retour-titre'
        className='grid grid-cols-3 gap-2 sm:flex'
      >
        {RETOURS.map((r) => (
          <Button
            key={r}
            variant={choisi === r ? 'default' : 'outline'}
            aria-pressed={choisi === r}
            disabled={envoi.isPending}
            onClick={() => envoi.mutate(r)}
            className='px-2 sm:px-4'
          >
            {envoi.isPending && envoi.variables === r && (
              <Loader2 className='animate-spin' />
            )}
            {LIBELLE_RETOUR[r]}
          </Button>
        ))}
      </div>
      {envoi.isError && (
        <p role='alert' className='text-sm text-destructive'>
          {messageErreur(envoi.error)}
        </p>
      )}
      {session.retour_adaptation && !envoi.isPending && (
        <p className='text-xs text-muted-foreground'>
          Merci, ton avis est enregistré.
        </p>
      )}
    </section>
  )
}

export function LigneReponse({
  reponse,
}: {
  reponse: ReponseSession & AvecSolution
}) {
  const [ouvert, setOuvert] = useState(false)
  const Icone =
    reponse.correcte === true
      ? Check
      : reponse.correcte === false
        ? X
        : CircleHelp
  const points =
    reponse.correcte === true ? 2 : reponse.correcte === false ? -1 : 0
  return (
    <Apparition as='li'>
      <Collapsible open={ouvert} onOpenChange={setOuvert}>
        <CollapsibleTrigger className='flex min-h-12 w-full items-start gap-3 px-3 py-2.5 text-start transition-colors hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none'>
          <span className='mt-0.5 w-5 shrink-0 text-xs text-muted-foreground tabular-nums'>
            {reponse.ordre}
          </span>
          <Icone
            className={cn(
              'mt-0.5 size-4 shrink-0',
              reponse.correcte === true && 'text-juste',
              reponse.correcte === false && 'text-faux',
              reponse.correcte === null && 'text-muted-foreground'
            )}
            aria-label={
              reponse.correcte === true
                ? 'Juste'
                : reponse.correcte === false
                  ? 'Faux'
                  : 'Sans réponse'
            }
          />
          <MathText
            texte={reponse.question.enonce}
            className={cn(
              'min-w-0 flex-1 text-sm',
              // Compact row: a statement that opens on a display formula stays
              // aligned with the others instead of floating centred.
              '[&_.katex-display>.katex]:text-start',
              !ouvert && 'line-clamp-2'
            )}
          />
          <span className='shrink-0 text-xs text-muted-foreground tabular-nums'>
            {signe(points)} · {duree(reponse.temps_ms)}
          </span>
          <ChevronDown
            className={cn(
              'mt-0.5 size-4 shrink-0 text-muted-foreground transition-transform duration-200 motion-reduce:transition-none',
              ouvert && 'rotate-180'
            )}
            aria-hidden
          />
        </CollapsibleTrigger>
        <CollapsibleContent className='overflow-x-auto px-3 pt-1 pb-4 sm:ps-11'>
          <Correction
            question={reponse.question}
            correcte={reponse.correcte}
            reponseDonnee={reponse.reponse_donnee}
            points={points}
          />
          <RetourErreur diagnostic={reponse.diagnostic} className='mt-3' />
          <CorrectionDetaillee solution={reponse.solution} className='mt-3' />
        </CollapsibleContent>
      </Collapsible>
    </Apparition>
  )
}
