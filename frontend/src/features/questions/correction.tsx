import { Bot, Check, CircleHelp, ShieldCheck, X } from 'lucide-react'
import { LETTRES, signe } from '@/lib/libelles'
import type { Provenance, QuestionCorrigee } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { MathText } from '@/components/math-text'

export function BadgeProvenance({ provenance }: { provenance: Provenance }) {
  if (provenance === 'corrige')
    return (
      <Badge variant='outline' className='gap-1'>
        <ShieldCheck aria-hidden />
        Corrigé officiel
      </Badge>
    )
  if (provenance === 'modele')
    return (
      <Badge
        variant='outline'
        className='gap-1 border-indice/50 text-indice-texte'
      >
        <Bot aria-hidden />
        Résolu par IA — à valider
      </Badge>
    )
  return null
}

/** Verdict line: correct / incorrect / no answer, with points. */
export function Verdict({
  correcte,
  points,
}: {
  correcte: boolean | null
  points?: number
}) {
  const libelle =
    correcte === true
      ? 'Bonne réponse'
      : correcte === false
        ? 'Réponse fausse'
        : 'Sans réponse'
  const Icone = correcte === true ? Check : correcte === false ? X : CircleHelp
  return (
    <div
      role='status'
      className={cn(
        'flex items-center gap-2 rounded-md border px-3 py-2 text-sm font-medium',
        correcte === true &&
          'border-juste/50 bg-juste-surface text-juste-texte',
        correcte === false && 'border-faux/50 bg-faux-surface text-faux-texte',
        correcte === null && 'bg-muted text-muted-foreground'
      )}
    >
      <Icone className='size-4' aria-hidden />
      {libelle}
      {points !== undefined && (
        <span className='ms-auto tabular-nums'>
          {signe(points)} {Math.abs(points) > 1 ? 'points' : 'point'}
        </span>
      )}
    </div>
  )
}

/** Expected answer for a short-answer question. */
export function ReponseAttendue({ question }: { question: QuestionCorrigee }) {
  const texte =
    question.reponse ||
    (question.reponse_numerique != null
      ? String(question.reponse_numerique)
      : '')
  if (!texte) return null
  return (
    <div className='rounded-md border p-3'>
      <div className='mb-1 text-xs font-medium text-muted-foreground'>
        Réponse attendue
      </div>
      <div className='flex flex-wrap items-baseline gap-x-2'>
        <MathText texte={texte} as='span' />
        {question.unite && (
          <MathText
            texte={question.unite}
            as='span'
            className='text-muted-foreground'
          />
        )}
      </div>
    </div>
  )
}

/** QCM options with the right one highlighted and the chosen one marked. */
export function OptionsCorrigees({
  question,
  choisie,
}: {
  question: QuestionCorrigee
  choisie: number | null
}) {
  return (
    <ul className='grid gap-2' aria-label='Propositions corrigées'>
      {question.options.map((option, i) => {
        const bonne = question.bonne_reponse === i
        const fausseChoisie = choisie === i && !bonne
        return (
          <li
            key={i}
            className={cn(
              'flex items-start gap-3 rounded-md border px-3 py-2',
              bonne && 'border-juste/50 bg-juste-surface',
              fausseChoisie && 'border-faux/50 bg-faux-surface'
            )}
          >
            <span
              className={cn(
                'mt-0.5 flex size-6 shrink-0 items-center justify-center rounded border text-xs font-semibold',
                bonne && 'border-juste bg-juste-texte text-background',
                fausseChoisie && 'border-faux bg-faux-texte text-background'
              )}
              aria-hidden
            >
              {LETTRES[i]}
            </span>
            <MathText texte={option} as='span' className='min-w-0 flex-1' />
            {bonne && (
              <span className='flex shrink-0 items-center gap-1 text-xs font-medium text-juste-texte'>
                <Check className='size-3.5' aria-hidden />
                Bonne réponse
              </span>
            )}
            {fausseChoisie && (
              <span className='flex shrink-0 items-center gap-1 text-xs font-medium text-faux-texte'>
                <X className='size-3.5' aria-hidden />
                Ton choix
              </span>
            )}
            {choisie === i && bonne && (
              <span className='sr-only'>(ton choix)</span>
            )}
          </li>
        )
      })}
    </ul>
  )
}

type CorrectionProps = {
  question: QuestionCorrigee
  correcte: boolean | null
  /** Raw answer sent: option index as string, text, or "". */
  reponseDonnee: string
  points?: number
  message?: string
}

export function Correction({
  question,
  correcte,
  reponseDonnee,
  points,
  message,
}: CorrectionProps) {
  const choisie =
    question.type === 'qcm' &&
    reponseDonnee !== '' &&
    !Number.isNaN(Number(reponseDonnee))
      ? Number(reponseDonnee)
      : null
  return (
    <div className='space-y-3'>
      <Verdict correcte={correcte} points={points} />
      {message && <p className='text-sm text-muted-foreground'>{message}</p>}
      {question.type === 'qcm' ? (
        <OptionsCorrigees question={question} choisie={choisie} />
      ) : (
        <>
          {reponseDonnee && (
            <div className='text-sm'>
              <span className='text-muted-foreground'>Ta réponse : </span>
              <span className='font-mono'>{reponseDonnee}</span>
            </div>
          )}
          <ReponseAttendue question={question} />
        </>
      )}
      {question.explication && (
        <div className='rounded-md bg-muted/60 p-3 text-sm'>
          <div className='mb-1 text-xs font-medium text-muted-foreground'>
            Explication
          </div>
          <MathText texte={question.explication} />
        </div>
      )}
      <BadgeProvenance provenance={question.provenance_reponse} />
    </div>
  )
}
