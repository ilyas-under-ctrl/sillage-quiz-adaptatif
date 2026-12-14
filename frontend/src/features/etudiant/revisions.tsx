import { CalendarCheck, Loader2, RotateCcw } from 'lucide-react'
import { motion } from 'motion/react'
import { LIBELLE_MATIERE } from '@/lib/libelles'
import type { EtatRevisions } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import { EASE_SILLAGE } from '@/components/mouvement/reglages'
import { useDemarrerSession } from '@/features/quiz/api'
import { useRevisions } from './api'
import { Section } from './commun'
import { INTERVALLES_BOITE, jourLong, pluriel } from './libelles'
import { PageHeader } from './page-header'

export function PageRevisions() {
  const requete = useRevisions()
  return (
    <main>
      <PageHeader titre='Révisions' />
      <div className='space-y-4 px-4 py-4'>
        {requete.isPending ? (
          <Chargement lignes={4} />
        ) : requete.isError ? (
          <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
        ) : requete.data.total === 0 ? (
          <Apparition>
            <Vide icone={CalendarCheck} titre="Rien à revoir aujourd'hui">
              Les questions que tu rates ou passes reviendront ici, au bon
              moment, jusqu'à ce que tu les maîtrises.
            </Vide>
          </Apparition>
        ) : (
          <Contenu etat={requete.data} />
        )}
      </div>
    </main>
  )
}

function Contenu({ etat }: { etat: EtatRevisions }) {
  const demarrer = useDemarrerSession()
  const matieres = Object.entries(etat.par_matiere).filter(([, n]) => n > 0)
  const lancer = (matiere: string) =>
    demarrer.mutate({ mode: 'revision', matiere })

  return (
    <Cascade className='space-y-4'>
      <Apparition
        as='section'
        aria-labelledby='dues-titre'
        className={cn(
          'rounded-xl p-5 sm:p-6',
          etat.dues > 0
            ? 'bg-primary text-primary-foreground'
            : 'border bg-card'
        )}
      >
        <h2 id='dues-titre' className='sr-only'>
          Révisions du jour
        </h2>
        <NombreAnime
          value={etat.dues}
          duree={0.6}
          className='block font-manrope text-6xl leading-none font-bold tracking-tight'
        />
        <p
          className={cn(
            'mt-2 text-pretty',
            etat.dues > 0 ? 'font-medium' : 'text-muted-foreground'
          )}
        >
          {etat.dues > 0
            ? `question${etat.dues > 1 ? 's' : ''} à revoir aujourd'hui`
            : "Rien à revoir aujourd'hui."}
          {etat.dues === 0 && etat.prochaine_date && (
            <span className='block'>
              Prochaine révision : {jourLong(etat.prochaine_date)}.
            </span>
          )}
        </p>
        {etat.dues > 0 && (
          <Button
            variant='secondary'
            className='mt-4 h-12 w-full text-base font-semibold sm:w-auto sm:px-8'
            disabled={demarrer.isPending}
            onClick={() => lancer('toutes')}
          >
            {demarrer.isPending && demarrer.variables?.matiere === 'toutes' ? (
              <Loader2 className='animate-spin' />
            ) : (
              <RotateCcw aria-hidden />
            )}
            Commencer la révision
          </Button>
        )}
      </Apparition>

      {matieres.length > 0 && (
        <Apparition>
          <Section titre='Par matière' id='matieres-titre'>
            <ul className='divide-y'>
              {matieres.map(([m, n]) => (
                <li
                  key={m}
                  className='flex min-h-14 items-center gap-3 py-2 first:pt-0 last:pb-0'
                >
                  <span className='min-w-0 flex-1'>
                    <span className='block font-medium'>
                      {LIBELLE_MATIERE[m] ?? m}
                    </span>
                    <span className='block text-sm text-muted-foreground tabular-nums'>
                      {pluriel(n, 'question')} à revoir
                    </span>
                  </span>
                  <Button
                    variant='outline'
                    className='h-10'
                    disabled={demarrer.isPending}
                    onClick={() => lancer(m)}
                  >
                    {demarrer.isPending &&
                      demarrer.variables?.matiere === m && (
                        <Loader2 className='animate-spin' />
                      )}
                    Réviser
                  </Button>
                </li>
              ))}
            </ul>
          </Section>
        </Apparition>
      )}

      <Apparition>
        <Boites etat={etat} />
      </Apparition>
    </Cascade>
  )
}

/** Leitner boxes: how many cards sit in each, and how often each comes back. */
function Boites({ etat }: { etat: EtatRevisions }) {
  const valeurs = INTERVALLES_BOITE.map(
    (_, i) => etat.par_boite[String(i + 1)] ?? 0
  )
  const max = Math.max(1, ...valeurs)
  return (
    <Section
      titre='Boîtes de mémoire'
      id='boites-titre'
      action={
        <span className='text-sm text-muted-foreground tabular-nums'>
          {pluriel(etat.total, 'carte')}
        </span>
      }
    >
      <ol className='grid grid-cols-5 gap-2' aria-label='Cartes par boîte'>
        {valeurs.map((n, i) => (
          <li
            key={i}
            className='flex flex-col items-center gap-1.5'
            aria-label={`Boîte ${i + 1} : ${pluriel(n, 'carte')}, revue tous les ${pluriel(INTERVALLES_BOITE[i], 'jour')}`}
          >
            <span
              className='font-manrope text-base font-bold tabular-nums'
              aria-hidden
            >
              {n}
            </span>
            <span
              className='flex h-28 w-full items-end overflow-hidden rounded-lg bg-muted'
              aria-hidden
            >
              <motion.span
                className='block h-full w-full origin-bottom rounded-lg bg-primary'
                style={{ opacity: 0.35 + (0.65 * (i + 1)) / 5 }}
                initial={{ scaleY: 0 }}
                animate={{ scaleY: n / max }}
                transition={{
                  duration: 0.6,
                  ease: EASE_SILLAGE,
                  delay: 0.2 + i * 0.06,
                }}
              />
            </span>
            <span className='text-xs font-medium' aria-hidden>
              Boîte {i + 1}
            </span>
            <span
              className='text-[11px] text-muted-foreground tabular-nums'
              aria-hidden
            >
              {INTERVALLES_BOITE[i]} j
            </span>
          </li>
        ))}
      </ol>
      <p className='mt-3 text-xs text-pretty text-muted-foreground'>
        Une bonne réponse fait monter la carte d'une boîte et espace la
        prochaine révision ; une erreur la renvoie en boîte 1.
      </p>
    </Section>
  )
}
