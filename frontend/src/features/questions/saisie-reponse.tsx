import { useEffect, useId } from 'react'
import { CircleHelp } from 'lucide-react'
import { LETTRES } from '@/lib/libelles'
import type { QuestionPublique } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { MathText } from '@/components/math-text'
import type { Saisie } from './saisie'

function cibleEditable(el: EventTarget | null): boolean {
  if (!(el instanceof HTMLElement)) return false
  return (
    el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)
  )
}

type SaisieReponseProps = {
  question: QuestionPublique
  saisie: Saisie
  onChange: (s: Saisie) => void
  disabled?: boolean
  /** Large tappable cards (student lesson player). */
  grand?: boolean
  /** Hide the inline "Je ne sais pas" choice (the player has its own button). */
  sansNsp?: boolean
}

/**
 * QCM options (radio, keys 1–6 / A–F), short-answer input with unit,
 * and a "Je ne sais pas" choice (key 0).
 */
export function SaisieReponse({
  question,
  saisie,
  onChange,
  disabled,
  grand = false,
  sansNsp = false,
}: SaisieReponseProps) {
  const id = useId()
  const qcm = question.type === 'qcm'
  const nbOptions = question.options.length

  useEffect(() => {
    if (disabled) return
    const surTouche = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || cibleEditable(e.target)) return
      if (document.querySelector('[role="dialog"], [role="alertdialog"]'))
        return
      const k = e.key.toUpperCase()
      if (k === '0') {
        e.preventDefault()
        onChange({ type: 'nsp' })
        return
      }
      if (!qcm) return
      let index = -1
      if (/^[1-9]$/.test(k)) index = Number(k) - 1
      else if (LETTRES.includes(k)) index = LETTRES.indexOf(k)
      if (index >= 0 && index < nbOptions) {
        e.preventDefault()
        onChange({ type: 'option', index })
      }
    }
    document.addEventListener('keydown', surTouche)
    return () => document.removeEventListener('keydown', surTouche)
  }, [disabled, qcm, nbOptions, onChange])

  const nsp = saisie?.type === 'nsp'

  return (
    <div className='space-y-2'>
      {qcm ? (
        <div
          role='radiogroup'
          aria-label='Propositions'
          className={cn('grid', grand ? 'gap-2.5' : 'gap-2')}
        >
          {question.options.map((option, i) => {
            const coche = saisie?.type === 'option' && saisie.index === i
            return (
              <button
                key={i}
                type='button'
                role='radio'
                aria-checked={coche}
                disabled={disabled}
                onClick={() => onChange({ type: 'option', index: i })}
                className={cn(
                  'flex w-full items-start gap-3 text-start transition-colors',
                  'focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none',
                  'disabled:cursor-not-allowed disabled:opacity-60',
                  grand
                    ? 'min-h-14 rounded-xl border-2 px-4 py-3 text-base transition-[transform,background-color,border-color] hover:bg-accent active:scale-[0.98] motion-reduce:active:scale-100'
                    : 'min-h-11 rounded-md border px-3 py-2 hover:bg-accent',
                  coche &&
                    (grand
                      ? 'border-primary bg-primary/5'
                      : 'border-primary bg-accent')
                )}
              >
                <span
                  className={cn(
                    'flex shrink-0 items-center justify-center border font-semibold',
                    grand
                      ? 'size-8 rounded-lg border-2 text-sm'
                      : 'mt-0.5 size-6 rounded text-xs',
                    coche && 'border-primary bg-primary text-primary-foreground'
                  )}
                  aria-hidden
                >
                  {LETTRES[i]}
                </span>
                <MathText
                  texte={option}
                  as='span'
                  className={cn('min-w-0 flex-1', grand && 'self-center')}
                />
                <span className='sr-only'>Touche {i + 1}</span>
              </button>
            )
          })}
        </div>
      ) : (
        <div className='space-y-1.5'>
          <Label htmlFor={`${id}-texte`}>Ta réponse</Label>
          <div className='flex items-center gap-2'>
            <Input
              id={`${id}-texte`}
              value={saisie?.type === 'texte' ? saisie.texte : ''}
              onChange={(e) =>
                onChange({ type: 'texte', texte: e.target.value })
              }
              disabled={disabled}
              autoComplete='off'
              inputMode='text'
              placeholder='ex. 3,2e-3 ou sqrt(2)/2'
              className={cn('font-mono', grand && 'h-12 text-base')}
            />
            {question.unite && (
              <span className='shrink-0 text-sm text-muted-foreground'>
                <MathText texte={question.unite} as='span' />
              </span>
            )}
          </div>
          <p className='text-xs text-muted-foreground'>
            Nombres, + − × / ^, sqrt, ln, exp, pi. Virgule ou point décimal.
          </p>
        </div>
      )}

      {!sansNsp && (
        <button
          type='button'
          role={qcm ? 'radio' : undefined}
          aria-checked={qcm ? nsp : undefined}
          aria-pressed={qcm ? undefined : nsp}
          disabled={disabled}
          onClick={() => onChange(nsp ? null : { type: 'nsp' })}
          className={cn(
            'flex min-h-10 w-full items-center gap-3 rounded-md border border-dashed px-3 py-2 text-start text-sm text-muted-foreground transition-colors',
            'focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none',
            'hover:bg-accent disabled:cursor-not-allowed disabled:opacity-60',
            nsp && 'border-solid border-primary bg-accent text-foreground'
          )}
        >
          <CircleHelp className='size-4 shrink-0' aria-hidden />
          Je ne sais pas
          <span className='ms-auto text-xs tabular-nums'>0 point</span>
        </button>
      )}
    </div>
  )
}
