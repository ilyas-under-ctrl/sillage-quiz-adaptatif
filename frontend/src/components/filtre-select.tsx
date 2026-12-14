import { useId } from 'react'
import { cn } from '@/lib/utils'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

const TOUS = '__tous'

/** Labelled filter select; "" means no filter. */
export function FiltreSelect({
  label,
  valeur,
  onChange,
  options,
  tous = 'Tous',
  className,
  disabled,
}: {
  label: string
  valeur: string
  onChange: (v: string) => void
  options: { valeur: string; libelle: React.ReactNode; disabled?: boolean }[]
  tous?: string | null
  className?: string
  disabled?: boolean
}) {
  const id = useId()
  return (
    <div className={cn('space-y-1', className)}>
      <Label htmlFor={id} className='text-xs text-muted-foreground'>
        {label}
      </Label>
      <Select
        value={valeur || (tous !== null ? TOUS : '')}
        onValueChange={(v) => onChange(v === TOUS ? '' : v)}
        disabled={disabled}
      >
        <SelectTrigger id={id} className='w-full'>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {tous !== null && <SelectItem value={TOUS}>{tous}</SelectItem>}
          {options.map((o) => (
            <SelectItem key={o.valeur} value={o.valeur} disabled={o.disabled}>
              {o.libelle}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  )
}
