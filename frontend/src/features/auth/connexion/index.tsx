import { useState } from 'react'
import { z } from 'zod'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { useQueryClient } from '@tanstack/react-query'
import { Link, useRouter, useSearch } from '@tanstack/react-router'
import { Loader2, LogIn } from 'lucide-react'
import { useAuthStore } from '@/stores/auth-store'
import { api, messageErreur, statutHttp } from '@/lib/api'
import type { Jetons } from '@/lib/types'
import { Button } from '@/components/ui/button'
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from '@/components/ui/form'
import { Input } from '@/components/ui/input'
import { PasswordInput } from '@/components/password-input'
import { AuthLayout } from '../auth-layout'
import { ErreurFormulaire } from '../erreur-formulaire'
import { CLASSE_CHAMP, CLASSE_LIEN_AUTH, CLASSE_MOT_DE_PASSE } from '../styles'

const schema = z.object({
  username: z.string().trim().min(1, "Saisis ton nom d'utilisateur."),
  password: z.string().min(1, 'Saisis ton mot de passe.'),
})

export function Connexion() {
  const { redirect } = useSearch({ from: '/(auth)/connexion' })
  const router = useRouter()
  const queryClient = useQueryClient()
  const setJetons = useAuthStore((s) => s.setJetons)
  const [erreur, setErreur] = useState<string | null>(null)

  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { username: '', password: '' },
  })

  async function onSubmit(data: z.infer<typeof schema>) {
    setErreur(null)
    try {
      const { data: jetons } = await api.post<Jetons>(
        '/api/auth/connexion/',
        data
      )
      setJetons(jetons.access, jetons.refresh)
      queryClient.clear()
      const cible =
        redirect && redirect.startsWith('/') && !redirect.startsWith('//')
          ? redirect
          : '/'
      // history.replace keeps the query string of the redirect target.
      router.history.replace(cible)
    } catch (e) {
      const statut = statutHttp(e)
      setErreur(
        statut === 401
          ? "Nom d'utilisateur ou mot de passe incorrect."
          : statut === 429
            ? 'Trop de tentatives. Attends une minute avant de réessayer.'
            : messageErreur(e)
      )
    }
  }

  return (
    <AuthLayout
      titre='Connexion'
      description={
        <>
          Pas encore de compte ?{' '}
          <Link to='/inscription' className={CLASSE_LIEN_AUTH}>
            Créer un compte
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
            name='password'
            render={({ field }) => (
              <FormItem>
                <FormLabel>Mot de passe</FormLabel>
                <FormControl>
                  <PasswordInput
                    autoComplete='current-password'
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
              <LogIn aria-hidden />
            )}
            Se connecter
          </Button>
        </form>
      </Form>
    </AuthLayout>
  )
}
