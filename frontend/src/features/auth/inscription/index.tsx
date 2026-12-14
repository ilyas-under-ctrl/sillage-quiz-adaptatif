import { useState } from 'react'
import { z } from 'zod'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { Loader2, UserPlus } from 'lucide-react'
import { useAuthStore } from '@/stores/auth-store'
import { api, messageErreur } from '@/lib/api'
import type { Utilisateur } from '@/lib/types'
import { CLE_MOI } from '@/hooks/use-moi'
import { Button } from '@/components/ui/button'
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from '@/components/ui/form'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { PasswordInput } from '@/components/password-input'
import { AuthLayout } from '../auth-layout'
import { ErreurFormulaire } from '../erreur-formulaire'
import { CLASSE_CHAMP, CLASSE_LIEN_AUTH, CLASSE_MOT_DE_PASSE } from '../styles'

const FILIERES = [
  { id: 'SM', libelle: 'Sciences mathématiques (SM)' },
  { id: 'PC', libelle: 'Sciences physiques (PC)' },
  { id: 'SVT', libelle: 'Sciences de la vie et de la Terre (SVT)' },
  { id: 'STE', libelle: 'Sciences et technologies électriques (STE)' },
  { id: 'STM', libelle: 'Sciences et technologies mécaniques (STM)' },
]

const schema = z
  .object({
    username: z
      .string()
      .trim()
      .min(3, 'Au moins 3 caractères.')
      .regex(/^[\w.@+-]+$/, 'Lettres, chiffres et . @ + - _ uniquement.'),
    first_name: z.string().trim().max(150),
    email: z.union([z.literal(''), z.email('Adresse e-mail invalide.')]),
    password: z.string().min(8, 'Au moins 8 caractères.'),
    confirmation: z.string(),
    filiere: z.string(),
  })
  .refine((d) => d.password === d.confirmation, {
    message: 'Les mots de passe ne correspondent pas.',
    path: ['confirmation'],
  })

type Valeurs = z.infer<typeof schema>

export function Inscription() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const setJetons = useAuthStore((s) => s.setJetons)
  const [erreur, setErreur] = useState<string | null>(null)

  const form = useForm<Valeurs>({
    resolver: zodResolver(schema),
    defaultValues: {
      username: '',
      first_name: '',
      email: '',
      password: '',
      confirmation: '',
      filiere: '',
    },
  })

  async function onSubmit({ confirmation: _c, ...data }: Valeurs) {
    setErreur(null)
    try {
      const { data: res } = await api.post<{
        utilisateur: Utilisateur
        access: string
        refresh: string
      }>('/api/auth/inscription/', data)
      queryClient.clear()
      setJetons(res.access, res.refresh)
      queryClient.setQueryData(CLE_MOI, res.utilisateur)
      navigate({ to: '/bienvenue', replace: true })
    } catch (e) {
      setErreur(messageErreur(e, "L'inscription a échoué."))
    }
  }

  return (
    <AuthLayout
      titre='Inscription'
      description={
        <>
          Déjà inscrit ?{' '}
          <Link to='/connexion' className={CLASSE_LIEN_AUTH}>
            Se connecter
          </Link>
        </>
      }
    >
      <Form {...form}>
        <form
          onSubmit={form.handleSubmit(onSubmit)}
          className='grid gap-4'
          noValidate
        >
          <FormField
            control={form.control}
            name='username'
            render={({ field }) => (
              <FormItem>
                <FormLabel>Nom d'utilisateur</FormLabel>
                <FormControl>
                  <Input
                    autoComplete='username'
                    autoCapitalize='none'
                    className={CLASSE_CHAMP}
                    {...field}
                  />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name='first_name'
            render={({ field }) => (
              <FormItem>
                <FormLabel>Prénom (facultatif)</FormLabel>
                <FormControl>
                  <Input
                    autoComplete='given-name'
                    className={CLASSE_CHAMP}
                    {...field}
                  />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name='email'
            render={({ field }) => (
              <FormItem>
                <FormLabel>E-mail (facultatif)</FormLabel>
                <FormControl>
                  <Input
                    type='email'
                    autoComplete='email'
                    className={CLASSE_CHAMP}
                    {...field}
                  />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name='filiere'
            render={({ field }) => (
              <FormItem>
                <FormLabel>Filière du bac</FormLabel>
                <Select value={field.value} onValueChange={field.onChange}>
                  <FormControl>
                    <SelectTrigger className='w-full data-[size=default]:h-11'>
                      <SelectValue placeholder='Choisir une filière' />
                    </SelectTrigger>
                  </FormControl>
                  <SelectContent>
                    {FILIERES.map((f) => (
                      <SelectItem key={f.id} value={f.id}>
                        {f.libelle}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name='password'
            render={({ field }) => (
              <FormItem>
                <FormLabel>Mot de passe</FormLabel>
                <FormControl>
                  <PasswordInput
                    autoComplete='new-password'
                    className={CLASSE_MOT_DE_PASSE}
                    {...field}
                  />
                </FormControl>
                <FormDescription>Au moins 8 caractères.</FormDescription>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name='confirmation'
            render={({ field }) => (
              <FormItem>
                <FormLabel>Confirmer le mot de passe</FormLabel>
                <FormControl>
                  <PasswordInput
                    autoComplete='new-password'
                    className={CLASSE_MOT_DE_PASSE}
                    {...field}
                  />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
          <ErreurFormulaire message={erreur} />
          <Button
            className='mt-2 h-11 w-full text-base font-semibold'
            disabled={form.formState.isSubmitting}
          >
            {form.formState.isSubmitting ? (
              <Loader2 className='animate-spin' />
            ) : (
              <UserPlus aria-hidden />
            )}
            Créer mon compte
          </Button>
        </form>
      </Form>
    </AuthLayout>
  )
}
