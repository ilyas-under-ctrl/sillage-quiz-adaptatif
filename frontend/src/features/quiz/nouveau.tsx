import { useState } from 'react'
import { useNavigate, useSearch } from '@tanstack/react-router'
import {
  BookMarked,
  ChevronDown,
  ClipboardCheck,
  Dices,
  Dumbbell,
  FlaskConical,
  Gauge,
  Loader2,
  PlayCircle,
  TrendingUpDown,
} from 'lucide-react'
import { motion } from 'motion/react'
import { LIBELLE_MODE, PORTEES } from '@/lib/libelles'
import type { Mode, Portee } from '@/lib/types'
import { cn } from '@/lib/utils'
import { useMoi } from '@/hooks/use-moi'
import { Button } from '@/components/ui/button'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { ChoixSegmente } from '@/components/choix-segmente'
import { Erreur } from '@/components/etats'
import { Main } from '@/components/layout/main'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { RESSORT } from '@/components/mouvement/reglages'
import { PageHeader } from '@/features/etudiant/page-header'
import { useChapitres, useDemarrerSession } from './api'

const MODES: { mode: Mode; icone: React.ElementType; description: string }[] = [
  {
    mode: 'diagnostic',
    icone: ClipboardCheck,
    description:
      'Série fixe (forme A ou B) pour mesurer ton niveau et ta progression.',
  },
  {
    mode: 'adaptatif',
    icone: Gauge,
    description: 'Chaque question est choisie selon tes réponses précédentes.',
  },
  {
    mode: 'entrainement',
    icone: Dumbbell,
    description: 'Questions variées autour de ton niveau, sans enjeu.',
  },
  {
    mode: 'chapitre',
    icone: BookMarked,
    description: 'Révise un seul chapitre du programme.',
  },
]

const BASELINES: {
  mode: Mode
  icone: React.ElementType
  description: string
}[] = [
  {
    mode: 'aleatoire',
    icone: Dices,
    description: 'Questions tirées au hasard (groupe témoin).',
  },
  {
    mode: 'staircase',
    icone: TrendingUpDown,
    description:
      'Plus difficile après une bonne réponse, plus facile après une erreur.',
  },
]

const LONGUEURS = [5, 10, 15, 20, 30, 40]
const LONGUEUR_PAR_DEFAUT: Partial<Record<Mode, number>> = { adaptatif: 20 }

type Concours = '' | 'ENSA' | 'ENSAM'

export function NouveauQuiz() {
  const search = useSearch({ from: '/_authenticated/_etudiant/quiz/nouveau' })
  const navigate = useNavigate({ from: '/quiz/nouveau' })
  const demarrer = useDemarrerSession()

  // Baselines (control policies of the experiment): staff only, also refused by the API.
  const { data: moi } = useMoi()
  const equipe = moi?.peut_valider === true
  const demande: Mode = search.mode ?? 'adaptatif'
  const mode: Mode =
    !equipe && BASELINES.some((b) => b.mode === demande) ? 'adaptatif' : demande
  const matiere: Portee = search.matiere ?? 'mathematiques'
  const [concours, setConcours] = useState<Concours>('')
  const [chapitre, setChapitre] = useState(search.chapitre ?? '')
  const [longueur, setLongueur] = useState<number | null>(null)
  const [baselinesOuvertes, setBaselinesOuvertes] = useState(
    mode === 'aleatoire' || mode === 'staircase'
  )

  const chapitres = useChapitres(mode === 'chapitre' ? matiere : undefined)
  const diagnostic = mode === 'diagnostic'
  const nbMax = longueur ?? LONGUEUR_PAR_DEFAUT[mode] ?? 15
  const chapitreManquant = mode === 'chapitre' && !chapitre

  const choisirMode = (m: Mode) =>
    navigate({
      search: (s) => ({ ...s, mode: m as typeof s.mode }),
      replace: true,
    })
  const choisirMatiere = (m: Portee) => {
    setChapitre('')
    navigate({
      search: (s) => ({ ...s, matiere: m, chapitre: undefined }),
      replace: true,
    })
  }

  const lancer = (e: React.FormEvent) => {
    e.preventDefault()
    if (chapitreManquant) return
    demarrer.mutate({
      mode,
      matiere,
      concours: diagnostic ? '' : concours,
      chapitre: mode === 'chapitre' ? chapitre : '',
      ...(diagnostic ? {} : { nb_max: nbMax }),
    })
  }

  return (
    <>
      <PageHeader
        titre='Entraînement libre'
        retour={{ to: '/profil', libelle: 'Retour au profil' }}
      />
      <Main>
        <form onSubmit={lancer} className='mx-auto max-w-3xl space-y-6'>
          <fieldset className='space-y-2'>
            <legend className='mb-2 text-sm font-medium'>Mode</legend>
            <Cascade
              role='radiogroup'
              aria-label='Mode'
              className='grid gap-2.5 sm:grid-cols-2'
            >
              {MODES.map((m) => (
                <Apparition key={m.mode} className='flex'>
                  <CarteMode
                    {...m}
                    actif={mode === m.mode}
                    onChoisir={choisirMode}
                  />
                </Apparition>
              ))}
            </Cascade>
            {equipe && (
              <Collapsible
                open={baselinesOuvertes}
                onOpenChange={setBaselinesOuvertes}
              >
                <CollapsibleTrigger asChild>
                  <Button
                    type='button'
                    variant='ghost'
                    className='px-2 text-muted-foreground'
                  >
                    <FlaskConical aria-hidden />
                    Baselines (expérience)
                    <ChevronDown
                      className={cn(
                        'transition-transform duration-200 motion-reduce:transition-none',
                        baselinesOuvertes && 'rotate-180'
                      )}
                      aria-hidden
                    />
                  </Button>
                </CollapsibleTrigger>
                <CollapsibleContent>
                  <div
                    role='radiogroup'
                    aria-label='Baselines'
                    className='grid gap-2 pt-2 sm:grid-cols-2'
                  >
                    {BASELINES.map((m) => (
                      <CarteMode
                        key={m.mode}
                        {...m}
                        actif={mode === m.mode}
                        onChoisir={choisirMode}
                      />
                    ))}
                  </div>
                </CollapsibleContent>
              </Collapsible>
            )}
          </fieldset>

          <Apparition delai={0.2} className='grid gap-5 sm:grid-cols-2'>
            <div className='space-y-2'>
              <div className='text-sm font-medium'>Matière</div>
              <ChoixSegmente
                label='Matière'
                valeur={matiere}
                onChange={choisirMatiere}
                options={PORTEES.map((p) => ({
                  valeur: p.id,
                  libelle: p.libelle,
                }))}
              />
            </div>

            <div className='space-y-2'>
              <div className='text-sm font-medium'>Concours</div>
              <ChoixSegmente
                label='Concours'
                valeur={diagnostic ? '' : concours}
                onChange={setConcours}
                disabled={diagnostic}
                options={[
                  { valeur: '', libelle: 'Les deux' },
                  { valeur: 'ENSA', libelle: 'ENSA' },
                  { valeur: 'ENSAM', libelle: 'ENSAM' },
                ]}
              />
            </div>

            {mode === 'chapitre' && (
              <div className='space-y-2 sm:col-span-2'>
                <Label htmlFor='chapitre'>Chapitre</Label>
                {chapitres.isError ? (
                  <Erreur
                    erreur={chapitres.error}
                    reessayer={() => chapitres.refetch()}
                  />
                ) : (
                  <Select value={chapitre} onValueChange={setChapitre}>
                    <SelectTrigger id='chapitre' className='w-full'>
                      <SelectValue
                        placeholder={
                          chapitres.isPending
                            ? 'Chargement…'
                            : 'Choisir un chapitre'
                        }
                      />
                    </SelectTrigger>
                    <SelectContent>
                      {chapitres.data?.map((c) => (
                        <SelectItem
                          key={c.code}
                          value={c.code}
                          disabled={!c.nb_questions}
                        >
                          <span className='text-muted-foreground tabular-nums'>
                            {c.code}
                          </span>
                          {c.nom}
                          <span className='text-xs text-muted-foreground tabular-nums'>
                            ({c.nb_questions ?? 0})
                          </span>
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )}
              </div>
            )}

            <div className='space-y-2'>
              <Label htmlFor='longueur'>Nombre de questions</Label>
              {diagnostic ? (
                <p className='text-sm text-muted-foreground'>
                  Fixé par la forme du test.
                </p>
              ) : (
                <Select
                  value={String(nbMax)}
                  onValueChange={(v) => setLongueur(Number(v))}
                >
                  <SelectTrigger id='longueur' className='w-full sm:w-40'>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {LONGUEURS.map((n) => (
                      <SelectItem key={n} value={String(n)}>
                        <span className='tabular-nums'>{n} questions</span>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
              {mode === 'adaptatif' && (
                <p className='text-xs text-muted-foreground'>
                  Le test peut s'arrêter avant si ton niveau est déjà estimé
                  avec précision.
                </p>
              )}
            </div>
          </Apparition>

          <Apparition delai={0.25} className='flex justify-end border-t pt-4'>
            <Button
              className='h-11 w-full text-base font-semibold sm:w-auto sm:px-6'
              disabled={demarrer.isPending || chapitreManquant}
            >
              {demarrer.isPending ? (
                <Loader2 className='animate-spin' />
              ) : (
                <PlayCircle aria-hidden />
              )}
              Commencer : {LIBELLE_MODE[mode].toLowerCase()}
            </Button>
          </Apparition>
        </form>
      </Main>
    </>
  )
}

function CarteMode({
  mode,
  icone: Icone,
  description,
  actif,
  onChoisir,
}: {
  mode: Mode
  icone: React.ElementType
  description: string
  actif: boolean
  onChoisir: (m: Mode) => void
}) {
  return (
    <button
      type='button'
      role='radio'
      aria-checked={actif}
      onClick={() => onChoisir(mode)}
      className={cn(
        'relative isolate flex min-h-16 w-full pression items-start gap-3 rounded-xl border bg-card p-3.5 text-start',
        'focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none',
        !actif && 'hover:bg-accent'
      )}
    >
      {actif && (
        <motion.span
          layoutId='mode-actif'
          transition={RESSORT}
          aria-hidden
          className='pointer-events-none absolute -inset-px -z-10 rounded-xl border-2 border-primary bg-primary/5'
        />
      )}
      <span
        aria-hidden
        className={cn(
          'relative grid size-9 shrink-0 place-items-center rounded-lg transition-colors duration-200',
          actif
            ? 'bg-primary text-primary-foreground'
            : 'bg-muted text-muted-foreground'
        )}
      >
        <Icone className='size-5' />
      </span>
      <span className='relative min-w-0'>
        <span className='block text-sm font-semibold'>
          {LIBELLE_MODE[mode]}
        </span>
        <span className='mt-0.5 block text-xs text-pretty text-muted-foreground'>
          {description}
        </span>
      </span>
    </button>
  )
}
