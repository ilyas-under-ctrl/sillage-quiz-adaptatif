import { useId, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import {
  ArrowLeft,
  Check,
  ClipboardCheck,
  Loader2,
  PlayCircle,
} from 'lucide-react'
import { motion } from 'motion/react'
import { api, messageErreur } from '@/lib/api'
import { LIBELLE_MATIERE, PORTEES } from '@/lib/libelles'
import type {
  Apprenant,
  ConcoursCible,
  ObjectifXp,
  TableauDeBord,
  Utilisateur,
} from '@/lib/types'
import { cn } from '@/lib/utils'
import { CLE_MOI, useMoi } from '@/hooks/use-moi'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Chargement } from '@/components/etats'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { DUREE, EASE_SILLAGE, RESSORT } from '@/components/mouvement/reglages'
import { TraceProgression } from '@/components/mouvement/trace-progression'
import { TransitionPhase } from '@/components/mouvement/transition-phase'
import { useDemarrerSession } from '@/features/quiz/api'
import { useApprenant, useModifierApprenant } from './api'
import { useEspaceEtudiant } from './espace'
import { OBJECTIFS, isoLocal } from './libelles'

const ETAPES = 4

/** Guided first run: concours, date, daily goal, then a first activity. */
export function Onboarding() {
  useEspaceEtudiant()
  const apprenant = useApprenant()
  const { data: moi } = useMoi()

  if (apprenant.isPending)
    return (
      <div className='mx-auto max-w-lg p-6'>
        <Chargement lignes={4} />
      </div>
    )

  // First run: start from the concours chosen at sign-up.
  const cibleInitiale: ConcoursCible = apprenant.data?.onboarding_fait
    ? apprenant.data.concours_cible
    : moi?.concours_vises.length === 1
      ? moi.concours_vises[0]
      : ''

  return (
    <Assistant
      key={`${apprenant.data ? 'pret' : 'sans'}-${moi ? 'moi' : ''}`}
      apprenant={apprenant.data}
      cibleInitiale={cibleInitiale}
    />
  )
}

function Assistant({
  apprenant,
  cibleInitiale,
}: {
  apprenant: Apprenant | undefined
  cibleInitiale: ConcoursCible
}) {
  const navigate = useNavigate()
  const modifier = useModifierApprenant()
  const queryClient = useQueryClient()
  const [etape, setEtape] = useState(0)
  const [cible, setCible] = useState<ConcoursCible>(cibleInitiale)
  const [date, setDate] = useState(apprenant?.date_concours ?? '')
  const [objectif, setObjectif] = useState<ObjectifXp>(
    (OBJECTIFS.find((o) => o.xp === apprenant?.objectif_xp_jour)?.xp ??
      50) as ObjectifXp
  )

  const enregistrer = () =>
    modifier.mutate(
      {
        concours_cible: cible,
        date_concours: date || null,
        objectif_xp_jour: objectif,
        onboarding_fait: true,
      },
      {
        onSuccess: () => {
          setEtape(3)
          // Asked only here (not at sign-up): keep the account's concours in step.
          api
            .patch<Utilisateur>('/api/moi/', {
              concours_vises: cible ? [cible] : ['ENSA', 'ENSAM'],
            })
            .then(({ data }) => queryClient.setQueryData(CLE_MOI, data))
            .catch(() => {})
        },
      }
    )

  const suivant = () => (etape === 2 ? enregistrer() : setEtape(etape + 1))

  return (
    <div className='flex min-h-svh flex-col bg-background'>
      <header className='mx-auto grid min-h-14 w-full max-w-lg grid-cols-[2.5rem_minmax(0,1fr)_2.5rem] items-center gap-3 px-4 pt-4'>
        {etape > 0 && etape < 3 ? (
          <Button
            variant='ghost'
            size='icon'
            className='-ms-2'
            onClick={() => setEtape(etape - 1)}
            aria-label='Étape précédente'
          >
            <ArrowLeft aria-hidden />
          </Button>
        ) : (
          <span aria-hidden />
        )}
        <TraceProgression
          value={etape + 1}
          max={ETAPES}
          label='Progression de la mise en route'
          valueText={`Étape ${etape + 1} sur ${ETAPES}`}
          className='mx-auto w-full max-w-60'
        />
        <span
          aria-hidden
          className='text-end text-sm font-medium text-muted-foreground tabular-nums'
        >
          {etape + 1}/{ETAPES}
        </span>
      </header>

      <main className='mx-auto flex w-full max-w-lg flex-1 flex-col px-4 pt-8 pb-36'>
        <Apparition>
          <TransitionPhase phase={etape}>
            {etape === 0 && (
              <Etape
                titre='Quel concours prépares-tu ?'
                texte='On adapte les concours blancs et ton compte à rebours.'
              >
                <Choix
                  label='Concours visé'
                  options={[
                    {
                      valeur: 'ENSA',
                      titre: 'ENSA',
                      detail: 'Écoles nationales des sciences appliquées',
                    },
                    {
                      valeur: 'ENSAM',
                      titre: 'ENSAM',
                      detail: "Écoles nationales supérieures d'arts et métiers",
                    },
                    { valeur: '', titre: 'Les deux', detail: 'ENSA et ENSAM' },
                  ]}
                  valeur={cible}
                  onChange={setCible}
                />
              </Etape>
            )}

            {etape === 1 && (
              <Etape
                titre='Quand a lieu ton concours ?'
                texte='Facultatif. Tu pourras la changer dans ton profil.'
              >
                <div className='space-y-2'>
                  <Label htmlFor='date-concours'>Date du concours</Label>
                  <Input
                    id='date-concours'
                    type='date'
                    min={isoLocal(new Date())}
                    value={date}
                    onChange={(e) => setDate(e.target.value)}
                    className='h-12 text-base'
                  />
                </div>
                <Button
                  variant='ghost'
                  className='mt-3 h-11 text-muted-foreground hover:text-foreground'
                  onClick={() => {
                    setDate('')
                    setEtape(2)
                  }}
                >
                  Je ne sais pas encore
                </Button>
              </Etape>
            )}

            {etape === 2 && (
              <Etape
                titre='Choisis ton objectif quotidien'
                texte='10 XP par bonne réponse, plus un bonus à la fin de chaque leçon.'
              >
                <Choix
                  label='Objectif quotidien'
                  options={OBJECTIFS.map((o) => ({
                    valeur: o.xp,
                    titre: o.nom,
                    detail: o.detail,
                    fin: `${o.xp} XP`,
                  }))}
                  valeur={objectif}
                  onChange={setObjectif}
                />
                {modifier.isError && (
                  <p role='alert' className='mt-3 text-sm text-destructive'>
                    {messageErreur(
                      modifier.error,
                      'Enregistrement impossible.'
                    )}
                  </p>
                )}
              </Etape>
            )}

            {etape === 3 && (
              <Proposition apprenant={modifier.data ?? apprenant} />
            )}
          </TransitionPhase>
        </Apparition>
      </main>

      {etape < 3 && (
        <div className='fixed inset-x-0 bottom-0 border-t bg-background pb-[env(safe-area-inset-bottom)]'>
          <Apparition
            delai={0.15}
            className='mx-auto flex max-w-lg flex-col gap-2 p-4'
          >
            <Button
              className='h-12 text-base font-semibold'
              onClick={suivant}
              disabled={modifier.isPending}
            >
              {modifier.isPending && <Loader2 className='animate-spin' />}
              {etape === 2 ? 'Valider' : 'Continuer'}
            </Button>
            {modifier.isError && (
              <Button
                variant='ghost'
                className='h-11'
                onClick={() => navigate({ to: '/', replace: true })}
              >
                Passer pour l'instant
              </Button>
            )}
          </Apparition>
        </div>
      )}
    </div>
  )
}

function Etape({
  titre,
  texte,
  children,
}: {
  titre: string
  texte: string
  children: React.ReactNode
}) {
  return (
    <section aria-labelledby='etape-titre'>
      <h1
        id='etape-titre'
        className='font-manrope text-2xl font-bold tracking-tight text-balance sm:text-3xl'
      >
        {titre}
      </h1>
      <p className='mt-2 mb-7 text-base text-pretty text-muted-foreground'>
        {texte}
      </p>
      {children}
    </section>
  )
}

function Choix<T extends string | number>({
  label,
  options,
  valeur,
  onChange,
}: {
  label: string
  options: { valeur: T; titre: string; detail: string; fin?: string }[]
  valeur: T
  onChange: (v: T) => void
}) {
  // One highlight per group: it slides from the old choice to the new one.
  const groupe = useId()
  return (
    <Cascade role='radiogroup' aria-label={label} className='grid gap-2.5'>
      {options.map((o) => {
        const actif = o.valeur === valeur
        return (
          <Apparition key={String(o.valeur)}>
            <button
              type='button'
              role='radio'
              aria-checked={actif}
              onClick={() => onChange(o.valeur)}
              className={cn(
                'relative isolate flex min-h-16 w-full pression items-center gap-3 rounded-xl border-2 px-4 py-3 text-start',
                'focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none',
                actif
                  ? 'border-transparent'
                  : 'border-border hover:border-muted-foreground/30 hover:bg-accent'
              )}
            >
              {actif && (
                <motion.span
                  layoutId={`choix-${groupe}`}
                  aria-hidden
                  className='absolute -inset-0.5 -z-10 rounded-xl border-2 border-primary bg-primary/[0.06]'
                  transition={RESSORT}
                />
              )}
              <span className='min-w-0 flex-1'>
                <span className='block font-semibold'>{o.titre}</span>
                <span className='block text-sm text-muted-foreground'>
                  {o.detail}
                </span>
              </span>
              {o.fin && (
                <span
                  className={cn(
                    'shrink-0 text-sm font-semibold tabular-nums',
                    actif ? 'text-primary' : 'text-muted-foreground'
                  )}
                >
                  {o.fin}
                </span>
              )}
              <span
                aria-hidden
                className={cn(
                  'grid size-6 shrink-0 place-items-center rounded-full border-2',
                  actif
                    ? 'border-primary bg-primary text-primary-foreground'
                    : 'border-muted-foreground/40'
                )}
              >
                {actif && (
                  <motion.span
                    initial={{ scale: 0.4, opacity: 0 }}
                    animate={{ scale: 1, opacity: 1 }}
                    transition={{ duration: DUREE.micro, ease: EASE_SILLAGE }}
                  >
                    <Check className='size-3.5' strokeWidth={3} />
                  </motion.span>
                )}
              </span>
            </button>
          </Apparition>
        )
      })}
    </Cascade>
  )
}

function Proposition({ apprenant }: { apprenant: Apprenant | undefined }) {
  const demarrer = useDemarrerSession()
  const tableau = useQuery({
    queryKey: ['tableau-de-bord'],
    queryFn: async () =>
      (await api.get<TableauDeBord>('/api/tableau-de-bord/')).data,
  })
  const diagnostics = PORTEES.filter(
    (p) =>
      tableau.data?.matieres[p.id]?.diagnostic.prochaine_forme &&
      (tableau.data?.matieres[p.id]?.diagnostic.faits.length ?? 0) === 0
  )
  const reco = apprenant?.recommandation

  return (
    <section aria-labelledby='etape-titre'>
      <h1
        id='etape-titre'
        className='font-manrope text-2xl font-bold tracking-tight text-balance sm:text-3xl'
      >
        C'est parti
      </h1>
      <p className='mt-2 mb-7 text-base text-pretty text-muted-foreground'>
        {diagnostics.length
          ? 'Un court test diagnostique mesure ton niveau de départ. Le parcours s’adapte ensuite à toi.'
          : 'Commence par la leçon recommandée. Le parcours s’adapte à tes réponses.'}
      </p>

      {tableau.isPending ? (
        <Chargement lignes={2} />
      ) : (
        <Apparition className='grid gap-2.5'>
          {diagnostics.map((p, i) => (
            <Button
              key={p.id}
              variant={i === 0 ? 'default' : 'outline'}
              className='h-14 justify-start text-base font-semibold'
              disabled={demarrer.isPending}
              onClick={() =>
                demarrer.mutate({ mode: 'diagnostic', matiere: p.id })
              }
            >
              {demarrer.isPending &&
              demarrer.variables?.mode === 'diagnostic' &&
              demarrer.variables.matiere === p.id ? (
                <Loader2 className='animate-spin' />
              ) : (
                <ClipboardCheck aria-hidden />
              )}
              Test diagnostique · {p.libelle}
            </Button>
          ))}
          {reco && (
            <Button
              variant={diagnostics.length ? 'outline' : 'default'}
              className='h-auto min-h-14 justify-start py-2 text-start text-base font-semibold whitespace-normal'
              disabled={demarrer.isPending}
              onClick={() =>
                demarrer.mutate({
                  mode: 'lecon',
                  matiere: reco.matiere,
                  chapitre: reco.chapitre,
                })
              }
            >
              {demarrer.isPending && demarrer.variables?.mode === 'lecon' ? (
                <Loader2 className='animate-spin' />
              ) : (
                <PlayCircle aria-hidden />
              )}
              <span className='min-w-0'>
                Première séance · {reco.nom}
                <span className='block text-sm font-normal opacity-80'>
                  {LIBELLE_MATIERE[reco.matiere] ?? reco.matiere}
                </span>
              </span>
            </Button>
          )}
          <Button asChild variant='ghost' className='h-12'>
            <Link to='/' replace>
              Plus tard, aller à l'accueil
            </Link>
          </Button>
        </Apparition>
      )}
    </section>
  )
}
