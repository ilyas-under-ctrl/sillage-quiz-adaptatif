import { useState } from 'react'
import { AxiosError } from 'axios'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import {
  ChartLine,
  Check,
  ChevronRight,
  Dumbbell,
  Library,
  Loader2,
  LogOut,
  ShieldCheck,
  Trash2,
  Trophy,
} from 'lucide-react'
import { motion } from 'motion/react'
import { toast } from 'sonner'
import { useAuthStore } from '@/stores/auth-store'
import { api, messageErreur } from '@/lib/api'
import type { Apprenant, ConcoursCible, ObjectifXp } from '@/lib/types'
import { cn } from '@/lib/utils'
import { useTheme } from '@/context/theme-provider'
import useDialogState from '@/hooks/use-dialog-state'
import { useMoi } from '@/hooks/use-moi'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ChoixSegmente } from '@/components/choix-segmente'
import { ConfirmDialog } from '@/components/confirm-dialog'
import { Chargement, Erreur } from '@/components/etats'
import { Apparition } from '@/components/mouvement/apparition'
import { RESSORT } from '@/components/mouvement/reglages'
import { PasswordInput } from '@/components/password-input'
import { SignOutDialog } from '@/components/sign-out-dialog'
import { useApprenant, useModifierApprenant } from './api'
import { Section } from './commun'
import {
  CIBLES,
  OBJECTIFS,
  isoLocal,
  libelleCible,
  nomObjectif,
} from './libelles'
import { PageHeader } from './page-header'

export function PageProfil() {
  const { data: moi } = useMoi()
  const apprenant = useApprenant()
  const [deconnexion, setDeconnexion] = useDialogState()
  const nom = moi ? moi.first_name || moi.username : ''

  return (
    <main>
      <PageHeader titre='Profil' />
      <div className='space-y-4 px-4 py-4'>
        <Apparition
          as='section'
          index={0}
          aria-label='Mon compte'
          className='flex items-center gap-4 py-1'
        >
          <span className='grid size-16 shrink-0 place-items-center rounded-full bg-primary font-manrope text-xl font-bold text-primary-foreground'>
            {(nom || '?').slice(0, 2).toUpperCase()}
          </span>
          <div className='min-w-0'>
            <p className='truncate font-manrope text-xl font-bold tracking-tight'>
              {nom || '…'}
            </p>
            <p className='truncate text-sm text-muted-foreground'>
              {moi ? `@${moi.username}` : ''}
              {moi?.filiere ? ` · ${moi.filiere}` : ''}
            </p>
            {apprenant.data && (
              <p className='mt-0.5 truncate text-sm text-muted-foreground tabular-nums'>
                Niveau {apprenant.data.niveau} ·{' '}
                {nomObjectif(apprenant.data.objectif_xp_jour)} ·{' '}
                {libelleCible(apprenant.data.concours_cible)}
              </p>
            )}
          </div>
        </Apparition>

        <Apparition index={1}>
          {apprenant.isPending ? (
            <Chargement lignes={3} />
          ) : apprenant.isError ? (
            <Erreur
              erreur={apprenant.error}
              reessayer={() => apprenant.refetch()}
            />
          ) : (
            <Objectifs
              key={JSON.stringify(apprenant.data)}
              apprenant={apprenant.data}
            />
          )}
        </Apparition>

        <Apparition index={2}>
          <Section titre='Apparence' id='apparence-titre'>
            <Theme />
          </Section>
        </Apparition>

        <Apparition index={3}>
          <Section titre='Mot de passe' id='mot-de-passe-titre'>
            <MotDePasse username={moi?.username ?? ''} />
          </Section>
        </Apparition>

        <Apparition
          as='div'
          index={4}
          className='overflow-hidden rounded-xl border bg-card'
        >
          <nav aria-label='Raccourcis'>
            <Raccourci to='/progres' icone={ChartLine} titre='Mes progrès' />
            <Raccourci to='/classement' icone={Trophy} titre='Classement' />
            <Raccourci
              to='/banque'
              icone={Library}
              titre='Banque de questions'
            />
            <Raccourci
              to='/quiz/nouveau'
              icone={Dumbbell}
              titre='Entraînement libre et tests'
            />
            {moi?.peut_valider && (
              <Raccourci
                to='/validation'
                icone={ShieldCheck}
                titre='Espace validation'
              />
            )}
          </nav>
        </Apparition>

        <Apparition index={5} className='space-y-4'>
          <Button
            variant='outline'
            className='h-11 w-full'
            onClick={() => setDeconnexion(true)}
          >
            <LogOut aria-hidden />
            Se déconnecter
          </Button>

          <SuppressionCompte username={moi?.username ?? ''} />
        </Apparition>
      </div>
      <SignOutDialog open={!!deconnexion} onOpenChange={setDeconnexion} />
    </main>
  )
}

function Raccourci({
  to,
  icone: Icone,
  titre,
}: {
  to: '/progres' | '/classement' | '/banque' | '/quiz/nouveau' | '/validation'
  icone: React.ElementType
  titre: string
}) {
  return (
    <Link
      to={to}
      className='group flex min-h-13 pression items-center gap-3 border-b px-4 py-3 last:border-b-0 hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none focus-visible:ring-inset'
    >
      <Icone
        className='size-5 text-muted-foreground transition-colors duration-150 group-hover:text-primary'
        aria-hidden
      />
      <span className='flex-1 font-medium'>{titre}</span>
      <ChevronRight
        className='size-4 text-muted-foreground transition-transform duration-200 group-hover:translate-x-0.5 motion-reduce:transition-none'
        aria-hidden
      />
    </Link>
  )
}

function Objectifs({ apprenant }: { apprenant: Apprenant }) {
  const modifier = useModifierApprenant()
  const [objectif, setObjectif] = useState<number>(apprenant.objectif_xp_jour)
  const [cible, setCible] = useState<ConcoursCible>(apprenant.concours_cible)
  const [date, setDate] = useState(apprenant.date_concours ?? '')
  const modifie =
    objectif !== apprenant.objectif_xp_jour ||
    cible !== apprenant.concours_cible ||
    (date || null) !== apprenant.date_concours

  return (
    <Section titre='Mon objectif' id='objectif-titre'>
      <form
        className='space-y-5'
        onSubmit={(e) => {
          e.preventDefault()
          modifier.mutate(
            {
              objectif_xp_jour: objectif as ObjectifXp,
              concours_cible: cible,
              date_concours: date || null,
            },
            { onSuccess: () => toast.success('Profil enregistré.') }
          )
        }}
      >
        <fieldset>
          <legend className='mb-2 text-sm font-medium'>
            Objectif quotidien
          </legend>
          <div
            role='radiogroup'
            aria-label='Objectif quotidien'
            className='grid grid-cols-2 gap-2 sm:grid-cols-4'
          >
            {OBJECTIFS.map((o) => {
              const actif = o.xp === objectif
              return (
                <button
                  key={o.xp}
                  type='button'
                  role='radio'
                  aria-checked={actif}
                  onClick={() => setObjectif(o.xp)}
                  className={cn(
                    'relative isolate flex min-h-18 pression flex-col items-start justify-center rounded-xl border px-3 py-2 text-start',
                    'focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none',
                    !actif && 'hover:bg-accent'
                  )}
                >
                  {actif && (
                    <motion.span
                      layoutId='objectif-actif'
                      transition={RESSORT}
                      className='absolute -inset-px -z-10 rounded-xl border-2 border-primary bg-primary/5'
                      aria-hidden
                    />
                  )}
                  <span className='flex w-full items-center justify-between gap-2 font-semibold'>
                    {o.nom}
                    {actif && (
                      <Check
                        className='size-4 shrink-0 text-primary'
                        aria-hidden
                      />
                    )}
                  </span>
                  <span className='text-sm text-muted-foreground tabular-nums'>
                    {o.xp} XP / jour
                  </span>
                  <span className='text-xs text-muted-foreground'>
                    {o.detail.replace(/^environ /, '≈ ')}
                  </span>
                </button>
              )
            })}
          </div>
        </fieldset>

        <div className='space-y-2'>
          <span className='block text-sm font-medium' id='cible-label'>
            Concours visé
          </span>
          <ChoixSegmente
            label='Concours visé'
            options={CIBLES}
            valeur={cible}
            onChange={setCible}
          />
        </div>

        <div className='space-y-2'>
          <Label htmlFor='date-concours'>Date du concours</Label>
          <div className='flex gap-2'>
            <Input
              id='date-concours'
              type='date'
              min={isoLocal(new Date())}
              value={date}
              onChange={(e) => setDate(e.target.value)}
              className='h-11 flex-1 sm:max-w-56'
            />
            {date && (
              <Button
                type='button'
                variant='ghost'
                className='h-11'
                onClick={() => setDate('')}
              >
                Effacer
              </Button>
            )}
          </div>
        </div>

        {modifier.isError && (
          <p role='alert' className='text-sm text-destructive'>
            {messageErreur(modifier.error, 'Enregistrement impossible.')}
          </p>
        )}
        <Button
          className='h-11 w-full sm:w-auto'
          disabled={!modifie || modifier.isPending}
        >
          {modifier.isPending && <Loader2 className='animate-spin' />}
          Enregistrer
        </Button>
      </form>
    </Section>
  )
}

function Theme() {
  const { theme, setTheme } = useTheme()
  return (
    <ChoixSegmente
      label='Thème'
      options={[
        { valeur: 'light', libelle: 'Clair' },
        { valeur: 'dark', libelle: 'Sombre' },
        { valeur: 'system', libelle: 'Système' },
      ]}
      valeur={theme}
      onChange={setTheme}
    />
  )
}

function MotDePasse({ username }: { username: string }) {
  const [ancien, setAncien] = useState('')
  const [nouveau, setNouveau] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const changer = useMutation({
    mutationFn: () => api.post('/api/moi/mot-de-passe/', { ancien, nouveau }),
    onSuccess: () => {
      setAncien('')
      setNouveau('')
      setConfirmation('')
      toast.success('Mot de passe modifié.')
    },
  })
  const differents = confirmation !== '' && confirmation !== nouveau
  const pret = ancien && nouveau.length >= 8 && confirmation === nouveau

  return (
    <form
      className='space-y-4'
      onSubmit={(e) => {
        e.preventDefault()
        if (pret) changer.mutate()
      }}
    >
      {/* Lets password managers pair the new password with the account. */}
      <input
        type='text'
        name='username'
        autoComplete='username'
        value={username}
        readOnly
        hidden
      />
      <div className='space-y-2'>
        <Label htmlFor='mdp-ancien'>Mot de passe actuel</Label>
        <PasswordInput
          id='mdp-ancien'
          autoComplete='current-password'
          value={ancien}
          onChange={(e) => setAncien(e.target.value)}
          className='sm:max-w-80 [&_input]:h-11'
        />
      </div>
      <div className='space-y-2'>
        <Label htmlFor='mdp-nouveau'>Nouveau mot de passe</Label>
        <PasswordInput
          id='mdp-nouveau'
          autoComplete='new-password'
          aria-describedby='mdp-nouveau-aide'
          value={nouveau}
          onChange={(e) => setNouveau(e.target.value)}
          className='sm:max-w-80 [&_input]:h-11'
        />
        <p id='mdp-nouveau-aide' className='text-sm text-muted-foreground'>
          Au moins 8 caractères.
        </p>
      </div>
      <div className='space-y-2'>
        <Label htmlFor='mdp-confirmation'>
          Confirmer le nouveau mot de passe
        </Label>
        <PasswordInput
          id='mdp-confirmation'
          autoComplete='new-password'
          aria-invalid={differents || undefined}
          aria-describedby={differents ? 'mdp-confirmation-erreur' : undefined}
          value={confirmation}
          onChange={(e) => setConfirmation(e.target.value)}
          className='sm:max-w-80 [&_input]:h-11'
        />
        {differents && (
          <p id='mdp-confirmation-erreur' className='text-sm text-destructive'>
            Les deux mots de passe ne correspondent pas.
          </p>
        )}
      </div>
      {changer.isError && (
        <p role='alert' className='text-sm text-destructive'>
          {erreurMotDePasse(changer.error)}
        </p>
      )}
      <Button
        className='h-11 w-full sm:w-auto'
        disabled={!pret || changer.isPending}
      >
        {changer.isPending && <Loader2 className='animate-spin' />}
        Changer le mot de passe
      </Button>
    </form>
  )
}

/** Validation messages are self-explanatory: show them without the API field names. */
function erreurMotDePasse(erreur: unknown): string {
  const donnees = erreur instanceof AxiosError ? erreur.response?.data : null
  if (
    erreur instanceof AxiosError &&
    erreur.response?.status === 400 &&
    donnees &&
    typeof donnees === 'object'
  )
    return Object.values(donnees).flat().map(String).join(' ')
  return messageErreur(erreur, 'Modification impossible.')
}

function SuppressionCompte({ username }: { username: string }) {
  const [ouvert, setOuvert] = useState(false)
  const [saisie, setSaisie] = useState('')
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const reset = useAuthStore((s) => s.reset)
  const suppression = useMutation({
    mutationFn: () => api.delete('/api/moi/'),
    onSuccess: () => {
      reset()
      queryClient.clear()
      toast.success('Ton compte et tes données ont été supprimés.')
      navigate({ to: '/inscription', replace: true })
    },
  })

  return (
    <section
      aria-labelledby='danger-titre'
      className='rounded-xl border border-destructive/30 p-4'
    >
      <h2 id='danger-titre' className='text-sm font-semibold'>
        Supprimer mon compte
      </h2>
      <p className='mt-1 text-sm text-muted-foreground'>
        Toutes tes réponses, ta progression et tes badges seront effacés
        définitivement.
      </p>
      <Button
        variant='outline'
        className='mt-3 h-11 border-destructive/40 text-destructive hover:bg-destructive/10 hover:text-destructive'
        onClick={() => setOuvert(true)}
      >
        <Trash2 aria-hidden />
        Supprimer mon compte
      </Button>
      <ConfirmDialog
        open={ouvert}
        onOpenChange={(o) => {
          setOuvert(o)
          if (!o) {
            setSaisie('')
            suppression.reset()
          }
        }}
        title='Supprimer définitivement ton compte ?'
        desc={
          <div className='space-y-3'>
            <p>
              Cette action est irréversible. Pour confirmer, tape ton nom
              d'utilisateur :{' '}
              <strong className='text-foreground'>{username}</strong>
            </p>
            <Input
              aria-label="Nom d'utilisateur"
              value={saisie}
              onChange={(e) => setSaisie(e.target.value)}
              autoComplete='off'
              autoCapitalize='none'
            />
            {suppression.isError && (
              <p role='alert' className='text-destructive'>
                {messageErreur(suppression.error)}
              </p>
            )}
          </div>
        }
        confirmText={
          suppression.isPending ? (
            <Loader2 className='animate-spin' />
          ) : (
            'Supprimer'
          )
        }
        destructive
        disabled={!username || saisie.trim() !== username}
        isLoading={suppression.isPending}
        handleConfirm={() => suppression.mutate()}
      />
    </section>
  )
}
