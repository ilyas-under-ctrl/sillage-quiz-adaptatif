import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import { Bot, CheckCheck, Flag, GitCompare, Shapes } from 'lucide-react'
import { LIBELLE_MATIERE, LIBELLE_STATUT, pourcent } from '@/lib/libelles'
import type { QuestionValidation } from '@/lib/types'
import { Badge } from '@/components/ui/badge'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { FiltreSelect } from '@/components/filtre-select'
import { Main } from '@/components/layout/main'
import { MathText } from '@/components/math-text'
import { LIBELLE_FILTRE, useFileValidation } from './api'

const STATUTS = [
  { valeur: 'a_valider', libelle: 'À valider' },
  { valeur: 'valide', libelle: 'Validées' },
  { valeur: 'rejete', libelle: 'Rejetées' },
  { valeur: 'brouillon', libelle: 'Brouillons' },
  { valeur: 'tous', libelle: 'Tous les statuts' },
]

export function Drapeaux({ q }: { q: QuestionValidation }) {
  return (
    <div className='flex flex-wrap gap-1'>
      {q.reponse_corrige && (
        <Badge
          variant='outline'
          className='border-red-500/50 text-red-700 dark:text-red-400'
        >
          <GitCompare aria-hidden />
          Corrigé ≠
        </Badge>
      )}
      {q.verification_solution === 'desaccord' && (
        <Badge
          variant='outline'
          className='border-red-500/50 text-red-700 dark:text-red-400'
        >
          <GitCompare aria-hidden />
          Résolution ≠
        </Badge>
      )}
      {q.chapitre_suggere && q.chapitre_suggere !== q.chapitre && (
        <Badge
          variant='outline'
          className='border-amber-500/50 text-amber-700 dark:text-amber-400'
        >
          <Shapes aria-hidden />
          Chapitre ?
        </Badge>
      )}
      {!!q.nb_signalements && (
        <Badge
          variant='outline'
          className='border-red-500/50 text-red-700 dark:text-red-400'
        >
          <Flag aria-hidden />
          {q.nb_signalements}
        </Badge>
      )}
      {q.provenance_reponse === 'modele' && (
        <Badge variant='outline' className='text-muted-foreground'>
          <Bot aria-hidden />
          IA
        </Badge>
      )}
      {q.doublon_de && (
        <Badge variant='outline' className='text-muted-foreground'>
          Doublon
        </Badge>
      )}
    </div>
  )
}

export function FileValidation() {
  const filtres = useSearch({ from: '/_authenticated/validation/' })
  const navigate = useNavigate({ from: '/validation/' })
  const requete = useFileValidation(filtres)

  const changer = (patch: Partial<typeof filtres>) =>
    navigate({ search: (s) => ({ ...s, ...patch }), replace: true })

  return (
    <Main className='space-y-4'>
      <div className='grid grid-cols-2 gap-3 md:grid-cols-4'>
        <FiltreSelect
          label='Statut'
          valeur={filtres.statut ?? 'a_valider'}
          onChange={(v) =>
            changer({ statut: v === 'a_valider' ? undefined : v })
          }
          options={STATUTS}
          tous={null}
        />
        <FiltreSelect
          label='Concours'
          valeur={filtres.concours ?? ''}
          onChange={(v) => changer({ concours: v || undefined })}
          options={[
            { valeur: 'ENSA', libelle: 'ENSA' },
            { valeur: 'ENSAM', libelle: 'ENSAM' },
          ]}
        />
        <FiltreSelect
          label='Matière'
          valeur={filtres.matiere ?? ''}
          onChange={(v) => changer({ matiere: v || undefined })}
          options={['mathematiques', 'physique', 'chimie'].map((m) => ({
            valeur: m,
            libelle: LIBELLE_MATIERE[m],
          }))}
          tous='Toutes'
        />
        <FiltreSelect
          label='Filtre'
          valeur={filtres.filtre ?? ''}
          onChange={(v) => changer({ filtre: v || undefined })}
          options={Object.entries(LIBELLE_FILTRE).map(([valeur, libelle]) => ({
            valeur,
            libelle,
          }))}
          tous='Aucun'
        />
      </div>

      {requete.isPending ? (
        <Chargement lignes={6} />
      ) : requete.isError ? (
        <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
      ) : requete.data.questions.length === 0 ? (
        <Vide icone={CheckCheck} titre='File vide'>
          Aucune question ne correspond à ces filtres.
        </Vide>
      ) : (
        <>
          <p className='text-sm text-muted-foreground tabular-nums'>
            {requete.data.total} question{requete.data.total > 1 ? 's' : ''},
            les plus douteuses d'abord (signalements, désaccords, faible
            confiance).
          </p>
          <ol className='divide-y rounded-md border'>
            {requete.data.questions.map((q, i) => (
              <li key={q.cle}>
                <Link
                  to='/validation/$cle'
                  params={{ cle: q.cle }}
                  search={filtres}
                  className='grid grid-cols-[2rem_1fr] gap-x-3 gap-y-1 px-3 py-2.5 hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none md:grid-cols-[2rem_minmax(0,1fr)_12rem_6rem]'
                >
                  <span className='pt-0.5 text-xs text-muted-foreground tabular-nums'>
                    {i + 1}
                  </span>
                  <div className='min-w-0'>
                    <div className='flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground'>
                      <span className='font-mono text-foreground'>{q.cle}</span>
                      <span>
                        {LIBELLE_MATIERE[q.matiere]} · {q.chapitre}{' '}
                        {q.chapitre_nom}
                      </span>
                    </div>
                    <MathText
                      texte={q.enonce}
                      className='line-clamp-2 text-sm'
                    />
                  </div>
                  <div className='col-start-2 md:col-start-3'>
                    <Drapeaux q={q} />
                  </div>
                  <div className='col-start-2 flex gap-3 text-xs text-muted-foreground tabular-nums md:col-start-4 md:flex-col md:gap-0 md:text-end'>
                    <span title='Priorité (plus bas = plus urgent)'>
                      prio {q.priorite.toFixed(2).replace('.', ',')}
                    </span>
                    <span title="Confiance d'extraction">
                      extr.{' '}
                      {pourcent(
                        q.confiance_extraction != null
                          ? q.confiance_extraction * 100
                          : null
                      )}
                    </span>
                    {filtres.statut && <span>{LIBELLE_STATUT[q.statut]}</span>}
                  </div>
                </Link>
              </li>
            ))}
          </ol>
        </>
      )}
    </Main>
  )
}
