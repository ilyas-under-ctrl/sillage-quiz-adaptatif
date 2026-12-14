import { Fragment, useMemo } from 'react'
import katex from 'katex'
import 'katex/dist/katex.min.css'
import { cn } from '@/lib/utils'

type Segment =
  | { type: 'texte'; valeur: string }
  | { type: 'math'; valeur: string; bloc: boolean }

/**
 * Split a string into plain-text and math segments.
 * `$$...$$` is display math, `$...$` inline math, `\$` a literal dollar.
 * An unclosed delimiter is kept as plain text.
 */
function decouper(source: string): Segment[] {
  const segments: Segment[] = []
  let texte = ''
  let i = 0
  const pousserTexte = () => {
    if (texte) segments.push({ type: 'texte', valeur: texte })
    texte = ''
  }
  while (i < source.length) {
    const c = source[i]
    if (c === '\\' && source[i + 1] === '$') {
      texte += '$'
      i += 2
      continue
    }
    if (c === '$') {
      const bloc = source[i + 1] === '$'
      const ouverture = bloc ? 2 : 1
      let j = i + ouverture
      let fin = -1
      while (j < source.length) {
        if (source[j] === '\\') {
          j += 2
          continue
        }
        if (source[j] === '$' && (!bloc || source[j + 1] === '$')) {
          fin = j
          break
        }
        j += 1
      }
      if (fin > i + ouverture - 1) {
        pousserTexte()
        segments.push({
          type: 'math',
          valeur: source.slice(i + ouverture, fin),
          bloc,
        })
        i = fin + ouverture
        continue
      }
    }
    texte += c
    i += 1
  }
  pousserTexte()
  return segments
}

function rendreMath(tex: string, bloc: boolean): string {
  return katex.renderToString(tex, {
    displayMode: bloc,
    throwOnError: false,
    strict: 'ignore',
    output: 'htmlAndMathml',
  })
}

/** Plain text with `\n` line breaks, rendered as React text nodes (escaped). */
function TexteBrut({ valeur }: { valeur: string }) {
  const lignes = valeur.split('\n')
  return (
    <>
      {lignes.map((ligne, k) => (
        <Fragment key={k}>
          {k > 0 && <br />}
          {ligne}
        </Fragment>
      ))}
    </>
  )
}

type MathTextProps = {
  texte: string | null | undefined
  className?: string
  /** Render as a block (div) instead of an inline span. */
  as?: 'div' | 'span'
}

/**
 * Renders text containing `$...$` / `$$...$$` maths and `\n` line breaks.
 * Only KaTeX output is injected as HTML; every text segment is a React text node.
 */
export function MathText({ texte, className, as = 'div' }: MathTextProps) {
  const segments = useMemo(() => {
    return decouper(texte ?? '').map((s) =>
      s.type === 'math' ? { ...s, html: rendreMath(s.valeur, s.bloc) } : s
    )
  }, [texte])

  const Tag = as
  return (
    <Tag className={cn('math-text leading-relaxed break-words', className)}>
      {segments.map((s, k) =>
        s.type === 'texte' ? (
          <TexteBrut key={k} valeur={s.valeur} />
        ) : s.bloc ? (
          <span
            key={k}
            className='my-2 block max-w-full overflow-x-auto overflow-y-hidden'
            // KaTeX output only (throwOnError: false), never user text.
            dangerouslySetInnerHTML={{ __html: 'html' in s ? s.html : '' }}
          />
        ) : (
          <span
            key={k}
            dangerouslySetInnerHTML={{ __html: 'html' in s ? s.html : '' }}
          />
        )
      )}
    </Tag>
  )
}
