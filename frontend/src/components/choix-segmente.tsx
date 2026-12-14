import { cn } from '@/lib/utils'

type Option<T extends string> = { valeur: T; libelle: React.ReactNode }

/** Segmented single-choice control (radio group of buttons). */
export function ChoixSegmente<T extends string>({
  options,
  valeur,
  onChange,
  label,
  disabled,
  className,
}: {
  options: Option<T>[]
  valeur: T
  onChange: (v: T) => void
  label: string
  disabled?: boolean
  className?: string
}) {
  return (
    <div
      role='radiogroup'
      aria-label={label}
      className={cn(
        'inline-flex w-full rounded-md border p-0.5 sm:w-auto',
        className
      )}
    >
      {options.map((o) => {
        const actif = o.valeur === valeur
        return (
          <button
            key={o.valeur}
            type='button'
            role='radio'
            aria-checked={actif}
            disabled={disabled}
            onClick={() => onChange(o.valeur)}
            className={cn(
              'h-10 flex-1 rounded-[5px] px-3 text-sm whitespace-nowrap transition-colors sm:flex-none',
              'focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none',
              'disabled:cursor-not-allowed disabled:opacity-50',
              actif
                ? 'bg-primary text-primary-foreground'
                : 'text-muted-foreground hover:bg-accent hover:text-foreground'
            )}
          >
            {o.libelle}
          </button>
        )
      })}
    </div>
  )
}
