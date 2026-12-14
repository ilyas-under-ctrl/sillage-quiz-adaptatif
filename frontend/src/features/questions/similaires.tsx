import { Link } from '@tanstack/react-router'
import { ArrowUpRight } from 'lucide-react'
import type { QuestionPublique } from '@/lib/types'
import { MathText } from '@/components/math-text'

/** Compact list of similar exercises, linking to the bank question page. */
export function ListeSimilaires({
  questions,
  nouvelOnglet = false,
}: {
  questions: (QuestionPublique & { score?: number })[]
  nouvelOnglet?: boolean
}) {
  if (!questions.length) return null
  return (
    <ul className='divide-y rounded-md border'>
      {questions.map((q) => (
        <li key={q.cle}>
          <Link
            to='/banque/$cle'
            params={{ cle: q.cle }}
            target={nouvelOnglet ? '_blank' : undefined}
            rel={nouvelOnglet ? 'noopener' : undefined}
            className='flex min-h-11 items-start gap-3 px-3 py-2 text-sm hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none'
          >
            <div className='min-w-0 flex-1'>
              <div className='text-xs text-muted-foreground'>
                {q.concours} {q.annee} · {q.chapitre_nom}
              </div>
              <MathText texte={q.enonce} className='line-clamp-2' />
            </div>
            <ArrowUpRight
              className='mt-1 size-4 shrink-0 text-muted-foreground'
              aria-hidden
            />
          </Link>
        </li>
      ))}
    </ul>
  )
}
