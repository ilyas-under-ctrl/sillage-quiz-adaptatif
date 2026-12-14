import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Loader2, RefreshCw } from 'lucide-react'
import { toast } from 'sonner'
import { api, messageErreur } from '@/lib/api'
import {
  LIBELLE_MATIERE,
  LIBELLE_RETOUR,
  LIBELLE_STATUT,
  LIBELLE_TYPE,
  pourcent,
} from '@/lib/libelles'
import type { Statistiques as Donnees } from '@/lib/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Chargement, Erreur } from '@/components/etats'
import { Main } from '@/components/layout/main'

const PROVENANCES: Record<string, string> = {
  corrige: 'Corrigé officiel',
  modele: 'Résolu par IA',
  '': 'Non renseignée',
}

export function Statistiques() {
  const queryClient = useQueryClient()
  const requete = useQuery({
    queryKey: ['validation', 'statistiques'],
    queryFn: async () =>
      (await api.get<Donnees>('/api/validation/statistiques/')).data,
  })

  const synchro = useMutation({
    mutationFn: async () =>
      (await api.post<{ items: number }>('/api/validation/synchroniser-ia/'))
        .data,
    onSuccess: (r) => {
      toast.success(`Moteur IA synchronisé : ${r.items} questions envoyées.`)
      queryClient.invalidateQueries({
        queryKey: ['validation', 'statistiques'],
      })
    },
    onError: (e) =>
      toast.error(messageErreur(e, 'Synchronisation impossible.')),
  })

  const ia = requete.data?.service_ia
  const iaOk = ia && ia['statut'] === 'ok'

  return (
    <Main className='space-y-6'>
      <div className='flex flex-col gap-3 rounded-md border p-3 sm:flex-row sm:items-center'>
        <div className='flex-1 text-sm'>
          <div className='flex items-center gap-2 font-medium'>
            Moteur IA
            {requete.data &&
              (iaOk ? (
                <Badge
                  variant='outline'
                  className='border-emerald-600/50 text-emerald-700 dark:text-emerald-400'
                >
                  en ligne
                </Badge>
              ) : (
                <Badge
                  variant='outline'
                  className='border-red-600/50 text-red-700 dark:text-red-400'
                >
                  indisponible
                </Badge>
              ))}
          </div>
          {ia && (
            <div className='text-xs text-muted-foreground tabular-nums'>
              {Object.entries(ia)
                .filter(([k]) => k !== 'statut')
                .map(([k, v]) => `${k.replace(/_/g, ' ')} : ${String(v)}`)
                .join(' · ')}
            </div>
          )}
        </div>
        <Button onClick={() => synchro.mutate()} disabled={synchro.isPending}>
          {synchro.isPending ? (
            <Loader2 className='animate-spin' />
          ) : (
            <RefreshCw aria-hidden />
          )}
          Synchroniser le moteur IA
        </Button>
      </div>

      {requete.isPending ? (
        <Chargement lignes={6} />
      ) : requete.isError ? (
        <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
      ) : (
        <Contenu d={requete.data} />
      )}
    </Main>
  )
}

function Contenu({ d }: { d: Donnees }) {
  return (
    <>
      <dl className='grid grid-cols-2 gap-px overflow-hidden rounded-md border bg-border sm:grid-cols-3 lg:grid-cols-6'>
        <Kpi libelle='Questions' valeur={d.questions} />
        <Kpi libelle='Relues' valeur={d.questions_relues} />
        <Kpi libelle='Corrigées' valeur={d.questions_corrigees} />
        <Kpi
          libelle='Taux de correction humaine'
          valeur={pourcent(
            d.taux_correction_humaine != null
              ? d.taux_correction_humaine * 100
              : null,
            1
          )}
        />
        <Kpi
          libelle='Confiance extraction moy.'
          valeur={pourcent(
            d.confiance_extraction_moyenne != null
              ? d.confiance_extraction_moyenne * 100
              : null,
            1
          )}
        />
        <Kpi libelle='Signalements ouverts' valeur={d.signalements_ouverts} />
        <Kpi libelle='Désaccords corrigé' valeur={d.desaccords_corrige} />
        <Kpi libelle='Désaccords chapitre' valeur={d.desaccords_chapitre} />
        <Kpi libelle='Doublons' valeur={d.doublons} />
        <Kpi libelle='Candidats actifs' valeur={d.utilisateurs_actifs} />
        <Kpi libelle='Réponses' valeur={d.reponses} />
        <Kpi
          libelle={`Gain diagnostique moy. (n = ${d.nb_gains})`}
          valeur={
            d.gain_moyen_diagnostic != null
              ? `${d.gain_moyen_diagnostic > 0 ? '+' : ''}${String(d.gain_moyen_diagnostic).replace('.', ',')} pts`
              : '—'
          }
        />
      </dl>

      <div className='grid gap-4 sm:grid-cols-2 lg:grid-cols-3'>
        <Repartition
          titre='Par statut'
          donnees={d.par_statut}
          libelles={LIBELLE_STATUT}
        />
        <Repartition titre='Par concours' donnees={d.par_concours} />
        <Repartition
          titre='Par matière'
          donnees={d.par_matiere}
          libelles={LIBELLE_MATIERE}
        />
        <Repartition
          titre='Provenance de la réponse'
          donnees={d.par_provenance}
          libelles={PROVENANCES}
        />
        <Repartition
          titre='Par type'
          donnees={d.par_type}
          libelles={LIBELLE_TYPE}
        />
        <Repartition
          titre='Corrections par champ'
          donnees={d.corrections_par_champ}
          mono
        />
        <Repartition
          titre="Retours sur l'adaptation"
          donnees={d.retours_adaptation}
          libelles={LIBELLE_RETOUR}
        />
      </div>

      <section className='space-y-2'>
        <h2 className='text-sm font-medium text-muted-foreground'>
          Questions les moins réussies (5 réponses ou plus)
        </h2>
        {d.questions_problematiques.length === 0 ? (
          <p className='text-sm text-muted-foreground'>
            Pas encore assez de réponses.
          </p>
        ) : (
          <ul className='divide-y rounded-md border text-sm'>
            {d.questions_problematiques.map((q) => (
              <li
                key={q.cle}
                className='flex items-center justify-between gap-3 px-3 py-2'
              >
                <Link
                  to='/validation/$cle'
                  params={{ cle: q.cle }}
                  search={{ statut: 'tous' }}
                  className='font-mono text-xs underline-offset-4 hover:underline'
                >
                  {q.cle}
                </Link>
                <span className='text-xs text-muted-foreground tabular-nums'>
                  {q.justes} / {q.n} justes · {pourcent((100 * q.justes) / q.n)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}

function Kpi({
  libelle,
  valeur,
}: {
  libelle: string
  valeur: number | string
}) {
  return (
    <div className='bg-card p-3'>
      <dt className='text-xs text-muted-foreground'>{libelle}</dt>
      <dd className='text-xl font-semibold tabular-nums'>{valeur}</dd>
    </div>
  )
}

function Repartition({
  titre,
  donnees,
  libelles = {},
  mono,
}: {
  titre: string
  donnees: Record<string, number>
  libelles?: Record<string, string>
  mono?: boolean
}) {
  const entrees = Object.entries(donnees).sort((a, b) => b[1] - a[1])
  const total = entrees.reduce((s, [, n]) => s + n, 0)
  return (
    <section className='space-y-2 rounded-md border p-3'>
      <h2 className='text-xs font-medium text-muted-foreground'>{titre}</h2>
      {entrees.length === 0 ? (
        <p className='text-sm text-muted-foreground'>—</p>
      ) : (
        <ul className='space-y-1.5'>
          {entrees.map(([cle, n]) => (
            <li key={cle} className='text-sm'>
              <div className='flex justify-between gap-2'>
                <span className={mono ? 'font-mono text-xs' : undefined}>
                  {libelles[cle] ?? (cle || '—')}
                </span>
                <span className='tabular-nums'>{n}</span>
              </div>
              <div
                className='mt-0.5 h-1 overflow-hidden rounded-full bg-muted'
                aria-hidden
              >
                <div
                  className='h-full bg-chart-2'
                  style={{ width: `${total ? (100 * n) / total : 0}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
