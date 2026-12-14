import { useMemo } from 'react'
import katex from 'katex'
import 'katex/dist/katex.min.css'
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import { cn } from '@/lib/utils'

/** KaTeX output only (throwOnError: false); never raw text from the sheet. */
function Tex({ tex, bloc }: { tex: string; bloc: boolean }) {
  const html = useMemo(
    () =>
      katex.renderToString(tex, {
        displayMode: bloc,
        throwOnError: false,
        strict: 'ignore',
        output: 'htmlAndMathml',
      }),
    [tex, bloc]
  )
  return bloc ? (
    <span
      className='my-3 block max-w-full overflow-x-auto overflow-y-hidden'
      dangerouslySetInnerHTML={{ __html: html }}
    />
  ) : (
    <span dangerouslySetInnerHTML={{ __html: html }} />
  )
}

function classes(valeur: unknown): string {
  return Array.isArray(valeur) ? valeur.join(' ') : String(valeur ?? '')
}

const COMPOSANTS: Components = {
  code({ className, children, node: _node, ...props }) {
    const c = classes(className)
    const tex = String(children ?? '').replace(/\n$/, '')
    if (c.includes('math-display')) return <Tex tex={tex} bloc />
    if (c.includes('math-inline')) return <Tex tex={tex} bloc={false} />
    return (
      <code
        className='rounded bg-muted px-1 py-0.5 font-mono text-[0.9em]'
        {...props}
      >
        {children}
      </code>
    )
  },
  pre({ children, node }) {
    const enfant = node?.children?.[0]
    if (
      enfant?.type === 'element' &&
      classes(enfant.properties?.className).includes('math-display')
    )
      return <>{children}</>
    return (
      <pre className='my-3 overflow-x-auto rounded-lg bg-muted p-3 text-sm [&_code]:bg-transparent [&_code]:p-0'>
        {children}
      </pre>
    )
  },
  table({ children }) {
    return (
      <div className='my-4 overflow-x-auto rounded-lg border'>
        <table className='w-full border-collapse text-sm'>{children}</table>
      </div>
    )
  },
  a({ children, href }) {
    return (
      <a
        href={href}
        target='_blank'
        rel='noopener noreferrer'
        className='font-medium text-primary underline underline-offset-4'
      >
        {children}
      </a>
    )
  },
  img({ src, alt }) {
    return (
      <img
        src={typeof src === 'string' ? src : undefined}
        alt={alt ?? ''}
        loading='lazy'
        className='my-3 h-auto max-w-full rounded-lg border bg-white'
      />
    )
  },
}

/** Drops a leading YAML front-matter block, if the API left one. */
function sansEnTete(source: string): string {
  return source.replace(/^\s*---\r?\n[\s\S]*?\r?\n---\r?\n?/, '')
}

/**
 * Course sheet: Markdown (GFM tables, lists) with `$…$` / `$$…$$` maths.
 * Raw HTML is not rendered (no rehype-raw); unsafe URLs are dropped by react-markdown.
 */
export function FicheMarkdown({
  contenu,
  className,
}: {
  contenu: string
  className?: string
}) {
  return (
    <div
      className={cn(
        'max-w-none text-[15px] leading-relaxed text-pretty break-words',
        '[&_h1]:mt-6 [&_h1]:mb-3 [&_h1]:text-xl [&_h1]:font-semibold [&_h1]:text-balance',
        '[&_h2]:mt-7 [&_h2]:mb-2 [&_h2]:border-b [&_h2]:pb-1 [&_h2]:text-lg [&_h2]:font-semibold [&_h2]:text-balance',
        '[&_h3]:mt-5 [&_h3]:mb-2 [&_h3]:font-semibold',
        '[&_h4]:mt-4 [&_h4]:mb-1 [&_h4]:font-medium',
        '[&_p]:my-2.5',
        '[&_li]:my-1 [&_li>p]:my-1 [&_ol]:my-2.5 [&_ol]:list-decimal [&_ol]:ps-5 [&_ul]:my-2.5 [&_ul]:list-disc [&_ul]:ps-5',
        '[&_blockquote]:my-3 [&_blockquote]:rounded-e-lg [&_blockquote]:border-s-4 [&_blockquote]:border-primary/40 [&_blockquote]:bg-muted/50 [&_blockquote]:px-3 [&_blockquote]:py-1',
        '[&_th]:border-b [&_th]:bg-muted/60 [&_th]:px-3 [&_th]:py-2 [&_th]:text-start [&_th]:font-semibold',
        '[&_td]:border-b [&_td]:px-3 [&_td]:py-2 [&_td]:align-top [&_tr:last-child_td]:border-b-0',
        '[&_hr]:my-6 [&_strong]:font-semibold',
        className
      )}
    >
      <Markdown remarkPlugins={[remarkGfm, remarkMath]} components={COMPOSANTS}>
        {sansEnTete(contenu)}
      </Markdown>
    </div>
  )
}
