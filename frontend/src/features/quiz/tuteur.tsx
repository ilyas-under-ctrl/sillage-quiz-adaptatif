import { useState } from 'react'
import { AxiosError } from 'axios'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  BookOpenCheck,
  ChevronDown,
  Lightbulb,
  Loader2,
  MessageCircleQuestion,
  Send,
} from 'lucide-react'
import { api, messageErreur } from '@/lib/api'
import type { DiagnosticErreur } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { Textarea } from '@/components/ui/textarea'
import { Apparition } from '@/components/mouvement/apparition'
import { FicheMarkdown } from '@/features/etudiant/fiche-markdown'
import { libelleCategorieErreur } from '@/features/etudiant/libelles'

/** Verified worked solution added by the quiz API once a question is answered. */
export type AvecSolution = { solution?: string | null }

type Quota = { jour: number; utilises: number; restants: number }
type IndiceTuteur = { niveau: number; texte: string; verifie: boolean }
type Echange = { role: 'eleve' | 'tuteur'; texte: string; verifie?: boolean }
type AideTuteur = {
  niveau_max: number
  indices: IndiceTuteur[]
  echanges: Echange[]
}
type EtatTuteur = {
  disponible: boolean
  raison: string | null
  detail: string | null
  quota: Quota
  repondue: boolean
  aide: AideTuteur
}
type ReponseTuteur = { aide: AideTuteur; quota: Quota }

/**
 * No API key on this server: the tutor is switched off, so it is hidden rather
 * than announced as unavailable under every question. Help already given stays
 * visible; temporary refusals (daily cap, quota) keep their message.
 */
function nonConfigure(e: EtatTuteur): boolean {
  return (
    e.raison === 'tuteur_indisponible' &&
    e.aide.indices.length === 0 &&
    e.aide.echanges.length === 0
  )
}

const NIVEAUX: Record<number, string> = {
  1: 'Coup de pouce',
  2: 'Méthode',
  3: 'Premières étapes',
}
const LONGUEUR_MAX = 500

const cleEtat = (sessionId: string, cle: string) =>
  ['tuteur', sessionId, cle] as const

/** Tutor errors carry a calm `detail`; never show the raw `code`. */
function messageTuteur(e: unknown): string {
  if (e instanceof AxiosError) {
    const detail = (e.response?.data as { detail?: unknown } | undefined)
      ?.detail
    if (typeof detail === 'string' && detail) return detail
  }
  return messageErreur(e, 'Le tuteur ne répond pas pour le moment.')
}

function useEtatTuteur(sessionId: string, cle: string) {
  return useQuery({
    queryKey: cleEtat(sessionId, cle),
    queryFn: async () =>
      (
        await api.get<EtatTuteur>('/api/tuteur/etat/', {
          params: { session: sessionId, cle },
        })
      ).data,
    retry: false,
    refetchOnWindowFocus: false,
  })
}

/** Keep the cached tutor state in sync with a successful hint / explanation. */
function useMajEtat(sessionId: string, cle: string) {
  const queryClient = useQueryClient()
  return (r: ReponseTuteur) =>
    queryClient.setQueryData<EtatTuteur>(cleEtat(sessionId, cle), (old) =>
      old ? { ...old, aide: r.aide, quota: r.quota } : old
    )
}

function Restantes({ quota }: { quota: Quota }) {
  return (
    <span className='text-xs text-muted-foreground tabular-nums'>
      {quota.restants} aide{quota.restants > 1 ? 's' : ''} restante
      {quota.restants > 1 ? 's' : ''} aujourd'hui
    </span>
  )
}

function MentionVerification({ verifie }: { verifie: boolean }) {
  return (
    <p className='mt-1 text-xs text-muted-foreground'>
      {verifie
        ? 'Appuyé sur une correction vérifiée.'
        : 'Aide générée par IA, non vérifiée.'}
    </p>
  )
}

/** Why the chosen option is wrong: the likely mistake and a targeted pointer (no answer given away). */
export function RetourErreur({
  diagnostic,
  className,
}: {
  diagnostic: DiagnosticErreur | null | undefined
  className?: string
}) {
  if (!diagnostic?.retour?.trim()) return null
  return (
    <Apparition
      as='section'
      aria-label='Ce qui a pu se passer'
      className={cn(
        'overflow-x-auto rounded-xl border border-indice/50 bg-indice-surface px-4 py-3 text-sm',
        className
      )}
    >
      <p className='flex flex-wrap items-center gap-x-2 gap-y-1 font-semibold text-indice-texte'>
        <Lightbulb className='size-4 shrink-0 text-indice-texte' aria-hidden />
        Ce qui a pu se passer
        <span className='ms-auto rounded-full border border-indice/40 px-2 py-0.5 text-xs font-medium'>
          {libelleCategorieErreur(diagnostic.categorie)}
        </span>
      </p>
      {diagnostic.erreur && (
        <p className='mt-1.5 text-pretty text-muted-foreground'>
          {diagnostic.erreur}
        </p>
      )}
      <FicheMarkdown contenu={diagnostic.retour} className='mt-1 text-sm' />
    </Apparition>
  )
}

/** « Correction détaillée » : collapsible Markdown + KaTeX, only when the API sends a verified one. */
export function CorrectionDetaillee({
  solution,
  className,
}: {
  solution: string | null | undefined
  className?: string
}) {
  const [ouvert, setOuvert] = useState(false)
  if (!solution?.trim()) return null
  return (
    <Apparition className={className}>
      <Collapsible
        open={ouvert}
        onOpenChange={setOuvert}
        className='rounded-xl border bg-card'
      >
        <CollapsibleTrigger className='flex min-h-12 w-full pression items-center gap-2 rounded-xl px-4 py-2 text-start text-sm font-semibold hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none'>
          <BookOpenCheck className='size-4 shrink-0 text-juste' aria-hidden />
          <span className='flex-1'>Correction détaillée</span>
          <ChevronDown
            className={cn(
              'size-4 shrink-0 text-muted-foreground transition-transform duration-200 motion-reduce:transition-none',
              ouvert && 'rotate-180'
            )}
            aria-hidden
          />
        </CollapsibleTrigger>
        <CollapsibleContent className='overflow-x-auto border-t px-4 pt-1 pb-3'>
          <Apparition index={0}>
            <FicheMarkdown contenu={solution} className='text-sm' />
          </Apparition>
        </CollapsibleContent>
      </Collapsible>
    </Apparition>
  )
}

/** « Demander un indice » before answering: levels 1 → 3 unlock one after another. */
export function IndicesTuteur({
  sessionId,
  cle,
  desactive,
}: {
  sessionId: string
  cle: string
  desactive?: boolean
}) {
  const etat = useEtatTuteur(sessionId, cle)
  const maj = useMajEtat(sessionId, cle)
  const demander = useMutation({
    mutationFn: async (niveau: number) =>
      (
        await api.post<ReponseTuteur & IndiceTuteur>('/api/tuteur/indice/', {
          session: Number(sessionId),
          cle,
          niveau,
        })
      ).data,
    onSuccess: maj,
  })

  // Tutor state unavailable (not migrated, network…): the question works without it.
  if (!etat.data || nonConfigure(etat.data)) return null
  const { aide, quota, disponible, detail } = etat.data
  const suivant = aide.niveau_max + 1

  return (
    <section aria-label='Indices' className='space-y-2'>
      {aide.indices.map((i) => (
        <Apparition
          key={i.niveau}
          className='overflow-x-auto rounded-xl border border-indice/40 bg-indice-surface px-4 py-3 text-sm'
        >
          <p className='flex items-center gap-1.5 text-xs font-semibold text-indice-texte'>
            <Lightbulb
              className='size-3.5 shrink-0 text-indice-texte'
              aria-hidden
            />
            Indice {i.niveau} · {NIVEAUX[i.niveau]}
          </p>
          <FicheMarkdown contenu={i.texte} className='text-sm [&_p]:my-1.5' />
          <MentionVerification verifie={i.verifie} />
        </Apparition>
      ))}
      {suivant <= 3 &&
        (disponible ? (
          <div className='flex flex-wrap items-center gap-x-3 gap-y-1'>
            <Button
              type='button'
              variant='outline'
              className='h-10'
              disabled={demander.isPending || desactive}
              onClick={() => demander.mutate(suivant)}
            >
              {demander.isPending ? (
                <Loader2 className='animate-spin' aria-hidden />
              ) : (
                <Lightbulb aria-hidden className='text-indice-texte' />
              )}
              {aide.niveau_max === 0
                ? 'Demander un indice'
                : `Indice suivant (${suivant}/3)`}
            </Button>
            <Restantes quota={quota} />
          </div>
        ) : (
          <p className='text-xs text-muted-foreground'>
            Indices indisponibles : {detail}
          </p>
        ))}
      {demander.isError && (
        <p role='status' className='text-sm text-muted-foreground'>
          {messageTuteur(demander.error)}
        </p>
      )}
    </section>
  )
}

/** « Pourquoi ? » after answering: a short chat grounded on the question and the student's answer. */
export function PourquoiTuteur({
  sessionId,
  cle,
  correcte,
  nsp,
}: {
  sessionId: string
  cle: string
  correcte: boolean | null
  nsp: boolean
}) {
  const etat = useEtatTuteur(sessionId, cle)
  const maj = useMajEtat(sessionId, cle)
  const [message, setMessage] = useState('')
  const envoyer = useMutation({
    mutationFn: async (texte: string) =>
      (
        await api.post<ReponseTuteur>('/api/tuteur/expliquer/', {
          session: Number(sessionId),
          cle,
          message: texte,
        })
      ).data,
    onSuccess: (r) => {
      maj(r)
      setMessage('')
    },
  })

  if (!etat.data || nonConfigure(etat.data)) return null
  const { aide, quota, disponible, detail } = etat.data
  const premiere =
    correcte === true
      ? 'Pourquoi est-ce la bonne réponse ?'
      : nsp
        ? 'Comment fallait-il faire ?'
        : 'Pourquoi ma réponse est-elle fausse ?'
  const texte = message.trim()

  return (
    <Apparition as='section' aria-label='Pourquoi ?' className='space-y-3'>
      {aide.echanges.length > 0 && (
        <ol className='space-y-2' aria-live='polite'>
          {aide.echanges.map((e, k) =>
            e.role === 'eleve' ? (
              <Apparition
                as='li'
                index={0}
                key={k}
                className='ms-8 rounded-xl rounded-ee-sm bg-muted px-3 py-2 text-sm break-words whitespace-pre-wrap'
              >
                {e.texte}
              </Apparition>
            ) : (
              <Apparition
                as='li'
                index={0}
                key={k}
                className='me-4 overflow-x-auto rounded-xl rounded-es-sm border bg-card px-3 py-2 text-sm'
              >
                <FicheMarkdown
                  contenu={e.texte}
                  className='text-sm [&_p]:my-1.5'
                />
                <MentionVerification verifie={e.verifie ?? false} />
              </Apparition>
            )
          )}
        </ol>
      )}

      {!disponible ? (
        <p className='text-xs text-muted-foreground'>
          Tuteur indisponible : {detail}
        </p>
      ) : aide.echanges.length === 0 ? (
        <div className='flex flex-wrap items-center gap-x-3 gap-y-1'>
          <Button
            type='button'
            variant='outline'
            className='h-10'
            disabled={envoyer.isPending}
            onClick={() => envoyer.mutate(premiere)}
          >
            {envoyer.isPending ? (
              <Loader2 className='animate-spin' aria-hidden />
            ) : (
              <MessageCircleQuestion aria-hidden />
            )}
            Pourquoi ?
          </Button>
          <Restantes quota={quota} />
        </div>
      ) : (
        <form
          className='space-y-2'
          onSubmit={(e) => {
            e.preventDefault()
            if (texte && !envoyer.isPending) envoyer.mutate(texte)
          }}
        >
          <Textarea
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            maxLength={LONGUEUR_MAX}
            rows={2}
            placeholder='Une autre question sur cet exercice ?'
            aria-label='Ta question au tuteur'
            disabled={envoyer.isPending}
          />
          <div className='flex items-center justify-between gap-3'>
            <Restantes quota={quota} />
            <Button
              type='submit'
              variant='outline'
              className='h-10'
              disabled={!texte || envoyer.isPending}
            >
              {envoyer.isPending ? (
                <Loader2 className='animate-spin' aria-hidden />
              ) : (
                <Send aria-hidden />
              )}
              Envoyer
            </Button>
          </div>
        </form>
      )}
      {envoyer.isError && (
        <p role='status' className='text-sm text-muted-foreground'>
          {messageTuteur(envoyer.error)}
        </p>
      )}
    </Apparition>
  )
}
