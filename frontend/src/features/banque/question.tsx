import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Link, useParams } from '@tanstack/react-router'
import { Check, Loader2, RotateCcw, X } from 'lucide-react'
import { api, messageErreur, statutHttp } from '@/lib/api'
import type { QuestionPublique, ResultatEssai, Similaire } from '@/lib/types'
import { Button } from '@/components/ui/button'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { Main } from '@/components/layout/main'
import { Apparition } from '@/components/mouvement/apparition'
import { TransitionPhase } from '@/components/mouvement/transition-phase'
import { useClesFavoris } from '@/features/etudiant/api'
import { BoutonFavori } from '@/features/etudiant/favori'
import { PageHeader } from '@/features/etudiant/page-header'
import { Correction, ReponseAttendue } from '@/features/questions/correction'
import { QuestionMeta, QuestionView } from '@/features/questions/question-view'
import {
  type Saisie,
  saisieComplete,
  valeurReponse,
} from '@/features/questions/saisie'
import { SaisieReponse } from '@/features/questions/saisie-reponse'
import { SignalerDialog } from '@/features/questions/signaler-dialog'
import { ListeSimilaires } from '@/features/questions/similaires'

export function QuestionBanque() {
  const { cle } = useParams({ from: '/_authenticated/_etudiant/banque/$cle' })
  const clesFavoris = useClesFavoris()
  const requete = useQuery({
    queryKey: ['question', cle],
    queryFn: async () =>
      (
        await api.get<QuestionPublique>(
          `/api/questions/${encodeURIComponent(cle)}/`
        )
      ).data,
  })

  return (
    <>
      <PageHeader
        titre='Question'
        retour={{ to: '/banque', libelle: 'Retour à la banque' }}
      >
        {requete.data && (
          <BoutonFavori
            cle={cle}
            favori={requete.data.favori ?? clesFavoris.has(cle)}
          />
        )}
      </PageHeader>
      <Main>
        <div className='mx-auto max-w-3xl space-y-6'>
          {requete.isPending ? (
            <Chargement lignes={5} />
          ) : requete.isError ? (
            statutHttp(requete.error) === 404 ? (
              <Vide
                titre='Question indisponible'
                action={
                  <Button asChild variant='outline'>
                    <Link to='/banque'>Retour à la banque</Link>
                  </Button>
                }
              >
                Elle a été retirée de la banque ou fait partie d'un test
                diagnostique.
              </Vide>
            ) : (
              <Erreur
                erreur={requete.error}
                reessayer={() => requete.refetch()}
              />
            )
          ) : (
            <>
              <Apparition>
                <Essai key={cle} question={requete.data} />
              </Apparition>
              <Apparition delai={0.12}>
                <Similaires cle={cle} />
              </Apparition>
            </>
          )}
        </div>
      </Main>
    </>
  )
}

function Essai({ question }: { question: QuestionPublique }) {
  const [saisie, setSaisie] = useState<Saisie>(null)
  const [resultat, setResultat] = useState<ResultatEssai | null>(null)

  const essayer = useMutation({
    mutationFn: async (autoEvaluation?: boolean) =>
      (
        await api.post<ResultatEssai>(
          `/api/questions/${encodeURIComponent(question.cle)}/essayer/`,
          {
            reponse: valeurReponse(saisie) ?? '',
            ...(autoEvaluation === undefined
              ? {}
              : { auto_evaluation: autoEvaluation }),
          }
        )
      ).data,
    onSuccess: setResultat,
  })

  const recommencer = () => {
    setResultat(null)
    setSaisie(null)
    essayer.reset()
  }

  const enAuto = resultat?.auto_evaluation_requise
  const corrige = resultat && !enAuto
  const phase = corrige ? 'correction' : enAuto ? 'auto' : 'saisie'

  return (
    <article className='space-y-5'>
      <QuestionMeta question={question} />
      <QuestionView question={question} />

      <TransitionPhase phase={phase} className='space-y-4'>
        {!resultat && (
          <form
            className='space-y-4'
            onSubmit={(e) => {
              e.preventDefault()
              if (saisieComplete(saisie)) essayer.mutate(undefined)
            }}
          >
            <SaisieReponse
              question={question}
              saisie={saisie}
              onChange={setSaisie}
              disabled={essayer.isPending}
            />
            {essayer.isError && (
              <p role='alert' className='text-sm text-destructive'>
                {messageErreur(essayer.error)}
              </p>
            )}
            <div className='flex justify-end'>
              <Button
                className='w-full sm:w-auto'
                disabled={!saisieComplete(saisie) || essayer.isPending}
              >
                {essayer.isPending ? (
                  <Loader2 className='animate-spin' />
                ) : (
                  <Check aria-hidden />
                )}
                Vérifier
              </Button>
            </div>
          </form>
        )}

        {enAuto && (
          <section
            className='space-y-3 rounded-lg border p-4'
            aria-label='Auto-évaluation'
          >
            <p className='text-sm'>
              Compare ta réponse avec la réponse attendue et juge-toi.
            </p>
            <div className='text-sm'>
              <span className='text-muted-foreground'>Ta réponse : </span>
              <span className='font-mono'>{valeurReponse(saisie)}</span>
            </div>
            <ReponseAttendue question={resultat.question} />
            <div className='grid gap-2 sm:grid-cols-2'>
              <Button
                variant='outline'
                className='bg-card'
                disabled={essayer.isPending}
                onClick={() => essayer.mutate(true)}
              >
                <Check className='text-juste' aria-hidden />
                J'avais juste
              </Button>
              <Button
                variant='outline'
                className='bg-card'
                disabled={essayer.isPending}
                onClick={() => essayer.mutate(false)}
              >
                <X className='text-faux' aria-hidden />
                J'avais faux
              </Button>
            </div>
          </section>
        )}

        {corrige && (
          <section className='space-y-4' aria-label='Correction'>
            <Correction
              question={resultat.question}
              correcte={resultat.correcte}
              reponseDonnee={valeurReponse(saisie) ?? ''}
              points={
                resultat.correcte === true
                  ? 2
                  : resultat.correcte === false
                    ? -1
                    : 0
              }
            />
            <div className='flex flex-col-reverse gap-2 border-t pt-4 sm:flex-row sm:justify-between'>
              <SignalerDialog cle={question.cle} />
              <Button variant='outline' onClick={recommencer}>
                <RotateCcw aria-hidden />
                Recommencer
              </Button>
            </div>
          </section>
        )}
      </TransitionPhase>

      {!corrige && (
        <div className='flex justify-start'>
          <SignalerDialog cle={question.cle} />
        </div>
      )}
    </article>
  )
}

function Similaires({ cle }: { cle: string }) {
  const requete = useQuery({
    queryKey: ['similaires', cle],
    queryFn: async () =>
      (
        await api.get<Similaire[]>(
          `/api/questions/${encodeURIComponent(cle)}/similaires/`
        )
      ).data,
  })
  return (
    <section aria-labelledby='similaires-titre' className='space-y-2'>
      <h2
        id='similaires-titre'
        className='font-manrope text-base font-semibold tracking-tight'
      >
        Exercices similaires
      </h2>
      {requete.isPending ? (
        <Chargement lignes={2} />
      ) : requete.isError ? (
        <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
      ) : requete.data.length === 0 ? (
        <p className='text-sm text-muted-foreground'>
          Aucun exercice proche trouvé (le moteur de similarité est peut-être
          indisponible).
        </p>
      ) : (
        <ListeSimilaires questions={requete.data} />
      )}
    </section>
  )
}
