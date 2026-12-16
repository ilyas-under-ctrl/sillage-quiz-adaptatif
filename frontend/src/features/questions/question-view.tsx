import { useState } from 'react'
import { ImageOff } from 'lucide-react'
import { mediaUrl } from '@/lib/api'
import { LIBELLE_DIFFICULTE, LIBELLE_TYPE } from '@/lib/libelles'
import type { QuestionPublique } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { MathText } from '@/components/math-text'

export function Figure({
  url,
  description,
  className,
}: {
  url: string | null
  description?: string
  className?: string
}) {
  const [erreur, setErreur] = useState(false)
  if (!url) return null
  if (erreur)
    return (
      <div className='flex items-center gap-2 rounded-md border border-dashed p-3 text-sm text-muted-foreground'>
        <ImageOff className='size-4' aria-hidden />
        Figure indisponible.
      </div>
    )
  return (
    <figure className={cn('my-1', className)}>
      <img
        src={mediaUrl(url)}
        alt={description || "Figure de l'énoncé"}
        loading='lazy'
        onError={() => setErreur(true)}
        className='max-h-[28rem] w-auto max-w-full rounded-md border bg-white object-contain p-1'
      />
    </figure>
  )
}

/** Meta line: concours, year, chapter, type, difficulty. */
export function QuestionMeta({
  question,
  className,
}: {
  question: QuestionPublique
  className?: string
}) {
  return (
    <div
      className={cn(
        'flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground',
        className
      )}
    >
      <Badge variant='outline' className='tabular-nums'>
        {question.concours} {question.annee ?? ''}
      </Badge>
      <span>{question.chapitre_nom}</span>
      <span aria-hidden>·</span>
      <span>{LIBELLE_TYPE[question.type] ?? question.type}</span>
      <span aria-hidden>·</span>
      <span>
        Difficulté{' '}
        {LIBELLE_DIFFICULTE[question.difficulte_estimee]?.toLowerCase() ??
          question.difficulte_estimee}
      </span>
    </div>
  )
}

/**
 * Context, statement and figure of a question (no answer). `soigne`: the
 * student player's reading style, the statement set in the serif (Fraunces).
 */
export function QuestionView({
  question,
  soigne = false,
}: {
  question: QuestionPublique
  soigne?: boolean
}) {
  return (
    <div className='min-w-0 space-y-4 overflow-x-auto'>
      {question.contexte && (
        <div className='rounded-md bg-muted/60 p-3 text-sm'>
          <MathText texte={question.contexte} />
        </div>
      )}
      <MathText
        texte={question.enonce}
        className={
          soigne
            ? 'font-enonce text-lg leading-relaxed text-pretty sm:text-xl'
            : 'text-base'
        }
      />
      <Figure
        key={question.figure_url ?? ''}
        url={question.figure_url}
        description={question.figure_description}
      />
    </div>
  )
}
