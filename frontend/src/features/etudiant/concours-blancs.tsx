import { useId, useState } from 'react'
import { useNavigate, useSearch } from '@tanstack/react-router'
import { Clock, FileText, Loader2, Play, SearchX, Trophy } from 'lucide-react'
import { motion } from 'motion/react'
import type { Annale } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/confirm-dialog'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { RESSORT } from '@/components/mouvement/reglages'
import { useDemarrerSession } from '@/features/quiz/api'
import { useAnnales } from './api'
import { jourCourt, pluriel } from './libelles'
import { PageHeader } from './page-header'

function dureeLisible(minutes: number): string {
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  if (!h) return `${m} min`
  return m ? `${h} h ${String(m).padStart(2, '0')}` : `${h} h`
}

const FILTRES_CONCOURS = [
  { valeur: undefined, libelle: 'Tous' },
  { valeur: 'ENSA', libelle: 'ENSA' },
  { valeur: 'ENSAM', libelle: 'ENSAM' },
] as const

const FILTRES_MATIERE = [
  { valeur: undefined, libelle: 'Toutes' },
  { valeur: 'mathematiques', libelle: 'Maths' },
  { valeur: 'physique-chimie', libelle: 'Physique-chimie' },
] as const

export function PageConcoursBlancs() {
  const filtres = useSearch({
    from: '/_authenticated/_etudiant/concours-blancs',
  })
  const navigate = useNavigate({ from: '/concours-blancs' })
  const requete = useAnnales()
  const [choisi, setChoisi] = useState<Annale | null>(null)
  const demarrer = useDemarrerSession()

  const liste = (requete.data ?? [])
    .filter((a) => !filtres.concours || a.concours === filtres.concours)
    .filter(
      (a) =>
        !filtres.matiere ||
        (filtres.matiere === 'mathematiques'
          ? a.matiere === 'mathematiques'
          : a.matiere !== 'mathematiques')
    )
    .sort((a, b) => b.annee - a.annee || a.sujet.localeCompare(b.sujet))

  return (
    <main>
      <PageHeader titre='Concours blancs' />
      <div className='space-y-4 px-4 py-4'>
        <p className='max-w-prose text-sm text-pretty text-muted-foreground'>
          De vraies épreuves, chronométrées, notées au barème officiel. La
          correction s'affiche à la fin.
        </p>

        <div className='flex flex-wrap gap-x-5 gap-y-2'>
          <Puces
            label='Concours'
            options={FILTRES_CONCOURS}
            valeur={filtres.concours}
            onChange={(v) =>
              navigate({
                search: (s) => ({ ...s, concours: v }),
                replace: true,
              })
            }
          />
          <Puces
            label='Matière'
            options={FILTRES_MATIERE}
            valeur={filtres.matiere}
            onChange={(v) =>
              navigate({
                search: (s) => ({ ...s, matiere: v }),
                replace: true,
              })
            }
          />
        </div>

        {requete.isPending ? (
          <Chargement lignes={4} />
        ) : requete.isError ? (
          <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
        ) : requete.data.length === 0 ? (
          <Apparition>
            <Vide icone={FileText} titre='Aucune épreuve disponible'>
              Les annales seront ajoutées au fur et à mesure.
            </Vide>
          </Apparition>
        ) : liste.length === 0 ? (
          <Apparition key='vide'>
            <Vide icone={SearchX} titre='Aucune épreuve pour ces filtres' />
          </Apparition>
        ) : (
          <Cascade
            as='ul'
            key={`${filtres.concours ?? ''}-${filtres.matiere ?? ''}`}
            pas={0.04}
            className='grid gap-3 sm:grid-cols-2'
          >
            {liste.map((a) => (
              <Apparition as='li' key={a.sujet}>
                <CarteAnnale annale={a} onCommencer={() => setChoisi(a)} />
              </Apparition>
            ))}
          </Cascade>
        )}
      </div>

      <ConfirmDialog
        open={!!choisi}
        onOpenChange={(o) => !o && setChoisi(null)}
        title={
          choisi
            ? `${choisi.concours} ${choisi.annee} · ${choisi.matiere_libelle}`
            : ''
        }
        desc={
          choisi ? (
            <ul className='list-disc space-y-1 ps-5 text-start'>
              <li className='tabular-nums'>
                {pluriel(choisi.nb_questions, 'question')},{' '}
                {dureeLisible(choisi.duree_minutes)} chrono en main.
              </li>
              <li>
                Pas de correction pendant l'épreuve, tout est corrigé à la fin.
              </li>
              <li>
                Barème : +2 bonne réponse, −1 réponse fausse, 0 « Je ne sais pas
                ».
              </li>
              <li>À la fin du temps, l'épreuve se termine toute seule.</li>
            </ul>
          ) : (
            ''
          )
        }
        confirmText={
          demarrer.isPending ? (
            <Loader2 className='animate-spin' />
          ) : (
            "Commencer l'épreuve"
          )
        }
        cancelBtnText='Plus tard'
        isLoading={demarrer.isPending}
        handleConfirm={() =>
          choisi &&
          demarrer.mutate(
            { mode: 'concours_blanc', sujet: choisi.sujet },
            { onSettled: () => setChoisi(null) }
          )
        }
      />
    </main>
  )
}

function Puces<T extends string | undefined>({
  label,
  options,
  valeur,
  onChange,
}: {
  label: string
  options: readonly { valeur: T; libelle: string }[]
  valeur: T
  onChange: (v: T) => void
}) {
  const groupe = useId()
  return (
    <div
      role='radiogroup'
      aria-label={label}
      className='flex flex-wrap gap-1.5'
    >
      {options.map((o) => {
        const actif = o.valeur === valeur
        return (
          <button
            key={o.libelle}
            type='button'
            role='radio'
            aria-checked={actif}
            onClick={() => onChange(o.valeur)}
            className={cn(
              'relative isolate h-10 pression rounded-full border px-4 text-sm font-medium whitespace-nowrap',
              'focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none',
              actif
                ? 'border-primary text-primary'
                : 'text-muted-foreground hover:bg-accent hover:text-foreground'
            )}
          >
            {actif && (
              <motion.span
                layoutId={`puce-${groupe}`}
                transition={RESSORT}
                className='absolute -inset-px -z-10 rounded-full border border-primary bg-primary/10'
                aria-hidden
              />
            )}
            {o.libelle}
          </button>
        )
      })}
    </div>
  )
}

function CarteAnnale({
  annale,
  onCommencer,
}: {
  annale: Annale
  onCommencer: () => void
}) {
  const tente = annale.tentatives > 0
  return (
    <article className='flex h-full flex-col rounded-xl border bg-card p-4 transition-colors duration-200 hover:border-primary/40'>
      <div className='flex items-start justify-between gap-3'>
        <div className='min-w-0'>
          <h2 className='font-manrope text-lg font-bold tracking-tight tabular-nums'>
            {annale.concours} {annale.annee}
          </h2>
          <p className='text-sm text-muted-foreground'>
            {annale.matiere_libelle}
          </p>
        </div>
        <span className='inline-flex shrink-0 items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium tabular-nums'>
          <Clock className='size-3.5' aria-hidden />
          {dureeLisible(annale.duree_minutes)}
        </span>
      </div>

      <p className='mt-2 text-sm text-muted-foreground tabular-nums'>
        {pluriel(annale.nb_questions, 'question')}
      </p>

      <div className='mt-3 flex items-center gap-2 border-t pt-3 text-sm'>
        <Trophy
          className={cn(
            'size-4 shrink-0',
            tente ? 'text-primary' : 'text-muted-foreground'
          )}
          aria-hidden
        />
        {tente ? (
          <span className='min-w-0 tabular-nums'>
            Meilleur :{' '}
            <strong className='font-semibold'>
              {annale.meilleur_bareme ?? '—'} pts
            </strong>
            {annale.meilleur_score != null &&
              ` · ${Math.round(annale.meilleur_score)} %`}
            <span className='block text-xs text-muted-foreground'>
              {pluriel(annale.tentatives, 'tentative')}
              {annale.derniere && `, dernière le ${jourCourt(annale.derniere)}`}
            </span>
          </span>
        ) : (
          <span className='text-muted-foreground'>Pas encore tenté</span>
        )}
      </div>

      <Button
        className='mt-4 h-11 w-full'
        onClick={onCommencer}
        aria-label={`${tente ? 'Recommencer' : 'Commencer'} : ${annale.concours} ${annale.annee}, ${annale.matiere_libelle}`}
      >
        <Play aria-hidden />
        {tente ? 'Recommencer' : 'Commencer'}
      </Button>
    </article>
  )
}
