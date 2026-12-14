import { Trophy } from 'lucide-react'
import type { Classement, LigneClassement } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import { useClassement } from './api'
import { jourCourt, nombre } from './libelles'
import { PageHeader } from './page-header'

export function PageClassement() {
  const requete = useClassement()
  return (
    <main>
      <PageHeader titre='Classement' />
      <div className='space-y-4 px-4 py-4'>
        {requete.isPending ? (
          <Chargement lignes={6} />
        ) : requete.isError ? (
          <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
        ) : (
          <Contenu classement={requete.data} />
        )}
      </div>
    </main>
  )
}

function Contenu({ classement: c }: { classement: Classement }) {
  const lignes = [...c.lignes].sort((a, b) => a.rang - b.rang)
  const top = lignes.filter((l) => !l.moi || l.rang <= 30)
  const moiHors = lignes.find((l) => l.moi && l.rang > 30)
  return (
    <>
      <Apparition
        as='section'
        aria-label='Ma position'
        className='flex items-center gap-4 rounded-xl border bg-card p-4 sm:p-5'
      >
        {c.moi?.rang ? (
          <p
            className='w-16 shrink-0 text-center font-manrope text-4xl leading-none font-bold tracking-tight text-primary tabular-nums'
            aria-hidden
          >
            {c.moi.rang}
            <sup className='text-base'>{c.moi.rang === 1 ? 'er' : 'e'}</sup>
          </p>
        ) : (
          <span className='grid size-12 shrink-0 place-items-center rounded-full bg-primary/10 text-primary'>
            <Trophy className='size-6' aria-hidden />
          </span>
        )}
        <div className='min-w-0'>
          {c.moi?.rang ? (
            <p className='text-lg font-semibold'>
              <span className='sr-only'>
                Tu es {c.moi.rang}
                {c.moi.rang === 1 ? 'er' : 'e'} avec{' '}
              </span>
              <NombreAnime value={c.moi.xp} format={nombre} /> XP cette semaine
            </p>
          ) : (
            <p className='text-lg font-semibold text-balance'>
              Gagne de l'XP pour entrer dans le classement
            </p>
          )}
          <p className='text-sm text-pretty text-muted-foreground'>
            Semaine du {jourCourt(c.debut)} au {jourCourt(c.fin)} · remise à
            zéro chaque lundi
          </p>
        </div>
      </Apparition>

      {lignes.length === 0 ? (
        <Apparition index={1}>
          <Vide icone={Trophy} titre='Personne ne joue encore cette semaine'>
            Termine une leçon pour prendre la première place.
          </Vide>
        </Apparition>
      ) : (
        <Cascade
          as='ol'
          pas={0.025}
          delai={0.08}
          className='overflow-hidden rounded-xl border bg-card'
          aria-label='Classement de la semaine'
        >
          {top.map((l) => (
            <Ligne key={`${l.rang}-${l.nom}`} ligne={l} />
          ))}
          {moiHors && (
            <>
              <li
                aria-hidden
                className='border-b py-1 text-center text-muted-foreground'
              >
                ⋯
              </li>
              <Ligne ligne={moiHors} />
            </>
          )}
        </Cascade>
      )}
    </>
  )
}

/** Podium ranks are set as larger accent type, not filled badges. */
const TYPE_PODIUM = [
  'text-2xl text-primary',
  'text-xl text-primary',
  'text-lg text-primary',
]

function Ligne({ ligne: l }: { ligne: LigneClassement }) {
  return (
    <Apparition
      as='li'
      className={cn(
        'flex min-h-14 items-center gap-3 border-b px-3 py-2 last:border-b-0',
        l.moi && 'bg-primary/10'
      )}
      aria-current={l.moi ? 'true' : undefined}
    >
      <span
        className={cn(
          'w-8 shrink-0 text-center font-manrope leading-none font-bold tabular-nums',
          l.rang <= 3
            ? TYPE_PODIUM[l.rang - 1]
            : 'text-sm text-muted-foreground'
        )}
      >
        {l.rang}
      </span>
      <span
        aria-hidden
        className={cn(
          'grid size-9 shrink-0 place-items-center rounded-full text-sm font-semibold',
          l.moi ? 'bg-primary text-primary-foreground' : 'bg-muted'
        )}
      >
        {l.nom.slice(0, 1).toUpperCase()}
      </span>
      <span className='min-w-0 flex-1'>
        <span
          className={cn(
            'block truncate',
            l.moi ? 'font-semibold' : 'font-medium'
          )}
        >
          {l.nom}
          {l.moi && (
            <span className='font-normal text-muted-foreground'> (toi)</span>
          )}
        </span>
        <span className='block text-xs text-muted-foreground tabular-nums'>
          Niveau {l.niveau}
        </span>
      </span>
      <span className='shrink-0 text-sm font-semibold tabular-nums'>
        {nombre(l.xp)}{' '}
        <span className='font-normal text-muted-foreground'>XP</span>
      </span>
    </Apparition>
  )
}
