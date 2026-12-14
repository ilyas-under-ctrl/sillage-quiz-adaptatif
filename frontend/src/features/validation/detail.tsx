import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams, useSearch } from '@tanstack/react-router'
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  Check,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Loader2,
  Plus,
  Save,
  Trash2,
  X,
} from 'lucide-react'
import { toast } from 'sonner'
import { api, mediaUrl, messageErreur, statutHttp } from '@/lib/api'
import {
  LETTRES,
  LIBELLE_DIFFICULTE,
  LIBELLE_MATIERE,
  LIBELLE_STATUT,
  dateCourte,
  pourcent,
} from '@/lib/libelles'
import type { QuestionValidation, Signalement } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { FiltreSelect } from '@/components/filtre-select'
import { Main } from '@/components/layout/main'
import { MathText } from '@/components/math-text'
import { BadgeProvenance } from '@/features/questions/correction'
import { Figure } from '@/features/questions/question-view'
import { useChapitres } from '@/features/quiz/api'
import { useFileValidation } from './api'
import { Drapeaux } from './file'

export function DetailValidation() {
  const { cle } = useParams({ from: '/_authenticated/validation/$cle' })
  const filtres = useSearch({ from: '/_authenticated/validation/$cle' })
  const navigate = useNavigate()
  const file = useFileValidation(filtres)

  const requete = useQuery({
    queryKey: ['validation', 'question', cle],
    queryFn: async () =>
      (
        await api.get<QuestionValidation>(
          `/api/validation/questions/${encodeURIComponent(cle)}/`
        )
      ).data,
  })

  const liste = file.data?.questions ?? []
  const index = liste.findIndex((q) => q.cle === cle)
  const precedente = index > 0 ? liste[index - 1] : undefined
  const suivante = index >= 0 ? liste[index + 1] : liste[0]

  const aller = (cible: QuestionValidation | undefined) => {
    if (cible)
      navigate({
        to: '/validation/$cle',
        params: { cle: cible.cle },
        search: filtres,
      })
    else navigate({ to: '/validation', search: filtres })
  }

  // J / K: next / previous item (outside text fields).
  useEffect(() => {
    const surTouche = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return
      const cible = e.target as HTMLElement | null
      if (
        cible?.closest(
          'input, textarea, select, [contenteditable="true"], [role="dialog"], [role="listbox"]'
        )
      )
        return
      if (e.key === 'j' || e.key === 'J') {
        e.preventDefault()
        if (suivante)
          navigate({
            to: '/validation/$cle',
            params: { cle: suivante.cle },
            search: filtres,
          })
      } else if (e.key === 'k' || e.key === 'K') {
        e.preventDefault()
        if (precedente)
          navigate({
            to: '/validation/$cle',
            params: { cle: precedente.cle },
            search: filtres,
          })
      }
    }
    document.addEventListener('keydown', surTouche)
    return () => document.removeEventListener('keydown', surTouche)
  }, [suivante, precedente, navigate, filtres])

  return (
    <Main fluid className='space-y-4'>
      <div className='flex flex-wrap items-center gap-2'>
        <Button asChild variant='ghost' className='px-2'>
          <Link to='/validation' search={filtres}>
            <ArrowLeft aria-hidden />
            File
          </Link>
        </Button>
        <span className='font-mono text-sm'>{cle}</span>
        {index >= 0 && (
          <span className='text-xs text-muted-foreground tabular-nums'>
            {index + 1} / {liste.length}
          </span>
        )}
        <div className='ms-auto flex items-center gap-1'>
          <Button
            variant='outline'
            size='icon'
            disabled={!precedente}
            onClick={() => aller(precedente)}
            aria-label='Question précédente (K)'
            title='Précédente (K)'
          >
            <ChevronLeft />
          </Button>
          <Button
            variant='outline'
            disabled={!suivante}
            onClick={() => aller(suivante)}
            title='Suivante (J)'
          >
            Suivante
            <kbd className='rounded border px-1 text-[10px] text-muted-foreground'>
              J
            </kbd>
            <ChevronRight aria-hidden />
          </Button>
        </div>
      </div>

      {requete.isPending ? (
        <Chargement lignes={8} />
      ) : requete.isError ? (
        statutHttp(requete.error) === 404 ? (
          <Vide titre='Question introuvable' />
        ) : (
          <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
        )
      ) : (
        <div className='grid grid-cols-1 gap-6 @4xl/content:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]'>
          <Source question={requete.data} />
          <Edition
            key={`${requete.data.cle}-${requete.data.modifie_le}`}
            question={requete.data}
            apresDecision={() =>
              aller(suivante?.cle === cle ? undefined : suivante)
            }
          />
        </div>
      )}
    </Main>
  )
}

/* ---------------- Left column: source page + context ---------------- */

export type SourceQuestion = Pick<
  QuestionValidation,
  | 'cle'
  | 'source_fichier'
  | 'source_page'
  | 'question_originale'
  | 'page_url'
  | 'figure_url'
  | 'figure_description'
  | 'figure_bbox'
>

/** Scanned source page (figure box outlined) and the cropped figure. Shows no answer. */
export function PageSource({ question: q }: { question: SourceQuestion }) {
  const bbox =
    Array.isArray(q.figure_bbox) && q.figure_bbox.length === 4
      ? q.figure_bbox
      : null
  const [erreurPage, setErreurPage] = useState(false)

  return (
    <>
      <section aria-label='Page source' className='space-y-2'>
        <div className='flex items-center justify-between gap-2 text-xs text-muted-foreground'>
          <span className='truncate'>
            {q.source_fichier || 'Source inconnue'}
            {q.source_page ? ` · page ${q.source_page}` : ''}
            {q.question_originale ? ` · ${q.question_originale}` : ''}
          </span>
          {q.page_url && !erreurPage && (
            <a
              href={mediaUrl(q.page_url)}
              target='_blank'
              rel='noopener'
              className='flex shrink-0 items-center gap-1 rounded px-1 py-2 hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none'
            >
              Ouvrir
              <ExternalLink className='size-3.5' aria-hidden />
            </a>
          )}
        </div>
        {q.page_url && !erreurPage ? (
          <div className='relative overflow-hidden rounded-md border bg-white'>
            <img
              src={mediaUrl(q.page_url)}
              alt={`Page source de ${q.cle}`}
              className='block h-auto w-full'
              onError={() => setErreurPage(true)}
            />
            {bbox && (
              <div
                className='pointer-events-none absolute border-2 border-red-600 bg-red-600/5'
                style={{
                  left: `${bbox[0] * 100}%`,
                  top: `${bbox[1] * 100}%`,
                  width: `${(bbox[2] - bbox[0]) * 100}%`,
                  height: `${(bbox[3] - bbox[1]) * 100}%`,
                }}
                aria-hidden
              />
            )}
          </div>
        ) : (
          <div className='rounded-md border border-dashed p-6 text-center text-sm text-muted-foreground'>
            Page source indisponible.
          </div>
        )}
        {bbox && (
          <p className='text-xs text-muted-foreground'>
            Cadre rouge : zone de la figure découpée.
          </p>
        )}
      </section>

      {q.figure_url && (
        <section aria-label='Figure découpée' className='space-y-1'>
          <h3 className='text-xs font-medium text-muted-foreground'>
            Figure découpée
          </h3>
          <Figure url={q.figure_url} description={q.figure_description} />
        </section>
      )}
    </>
  )
}

function Source({ question: q }: { question: QuestionValidation }) {
  const signalements = useQuery({
    queryKey: ['validation', 'signalements'],
    queryFn: async () =>
      (await api.get<Signalement[]>('/api/validation/signalements/')).data,
    enabled: !!q.nb_signalements,
  })
  const miens = (signalements.data ?? []).filter((s) => s.question === q.cle)

  return (
    <div className='space-y-4 @4xl/content:sticky @4xl/content:top-20 @4xl/content:max-h-[calc(100svh-6rem)] @4xl/content:overflow-y-auto @4xl/content:pe-1'>
      <PageSource question={q} />

      <section
        aria-label='Métadonnées'
        className='space-y-3 rounded-md border p-3 text-sm'
      >
        <div className='flex flex-wrap items-center gap-2'>
          <Badge variant='secondary'>{LIBELLE_STATUT[q.statut]}</Badge>
          <BadgeProvenance provenance={q.provenance_reponse} />
          <Drapeaux q={q} />
        </div>
        <dl className='grid grid-cols-2 gap-x-4 gap-y-2 text-xs sm:grid-cols-3'>
          <Info
            libelle='Confiance extraction'
            valeur={pct(q.confiance_extraction)}
          />
          <Info
            libelle='Confiance classement'
            valeur={pct(q.confiance_classement)}
          />
          <Info
            libelle='Confiance calibration'
            valeur={pct(q.confiance_calibration)}
          />
          <Info
            libelle='Priorité'
            valeur={q.priorite.toFixed(2).replace('.', ',')}
          />
          <Info libelle='Réponses reçues' valeur={String(q.nb_reponses)} />
          <Info libelle='IRT (a, b, c)' valeur={`${q.a} · ${q.b} · ${q.c}`} />
          <Info
            libelle='Concours'
            valeur={`${q.concours} ${q.annee ?? ''} ${q.filiere}`}
          />
          <Info libelle='Annotateur' valeur={q.annotateur || '—'} />
          <Info libelle='Modifiée' valeur={dateCourte(q.modifie_le)} />
          {q.doublon_de && (
            <Info libelle='Doublon de' valeur={q.doublon_de} mono />
          )}
          {q.depend_de && (
            <Info libelle='Dépend de' valeur={q.depend_de} mono />
          )}
          {q.forme && <Info libelle='Forme diagnostique' valeur={q.forme} />}
        </dl>
      </section>

      {q.reponse_corrige && (
        <section className='space-y-1 rounded-md border border-red-500/40 bg-red-500/5 p-3 text-sm'>
          <h3 className='text-xs font-medium text-red-700 dark:text-red-400'>
            Réponse du corrigé publié (différente de la réponse retenue)
          </h3>
          <MathText texte={q.reponse_corrige} />
        </section>
      )}

      {q.verification_solution && q.solution && (
        <section
          className={
            q.verification_solution === 'desaccord'
              ? 'space-y-2 rounded-md border border-red-500/40 bg-red-500/5 p-3 text-sm'
              : 'space-y-2 rounded-md border p-3 text-sm'
          }
        >
          <h3 className='text-xs font-medium text-muted-foreground'>
            Résolution indépendante (sans voir la réponse retenue) :{' '}
            {
              {
                accord: 'même réponse',
                desaccord: 'autre réponse',
                incertain: 'non tranchée',
              }[q.verification_solution]
            }
          </h3>
          {q.solution_reponse && (
            <div>
              <span className='text-muted-foreground'>Réponse trouvée : </span>
              <MathText texte={q.solution_reponse} />
            </div>
          )}
          <details>
            <summary className='cursor-pointer text-xs text-muted-foreground'>
              Correction rédigée (montrée aux élèves seulement en cas d'accord)
            </summary>
            <div className='mt-2 whitespace-pre-line'>
              <MathText texte={q.solution} />
            </div>
          </details>
        </section>
      )}

      {q.notes && (
        <section className='space-y-1 rounded-md border p-3 text-sm'>
          <h3 className='text-xs font-medium text-muted-foreground'>
            Notes de l'extraction
          </h3>
          <MathText texte={q.notes} />
        </section>
      )}

      {!!q.nb_signalements && (
        <section className='space-y-2 rounded-md border p-3 text-sm'>
          <h3 className='text-xs font-medium text-muted-foreground'>
            Signalements ({q.nb_signalements})
          </h3>
          {signalements.isPending ? (
            <Chargement lignes={1} />
          ) : signalements.isError ? (
            <Erreur erreur={signalements.error} />
          ) : miens.length === 0 ? (
            <p className='text-muted-foreground'>Signalements déjà traités.</p>
          ) : (
            <ul className='space-y-2'>
              {miens.map((s) => (
                <li key={s.id}>
                  <div className='text-xs text-muted-foreground'>
                    {s.utilisateur} · {dateCourte(s.cree_le)}
                  </div>
                  <p className='whitespace-pre-wrap'>{s.message}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  )
}

function pct(v: number | null | undefined) {
  return pourcent(v != null ? v * 100 : null)
}

function Info({
  libelle,
  valeur,
  mono,
}: {
  libelle: string
  valeur: string
  mono?: boolean
}) {
  return (
    <div className='min-w-0'>
      <dt className='text-muted-foreground'>{libelle}</dt>
      <dd className={cn('truncate tabular-nums', mono && 'font-mono')}>
        {valeur}
      </dd>
    </div>
  )
}

/* ---------------- Right column: edit form ---------------- */

type Formulaire = {
  enonce: string
  contexte: string
  type: 'qcm' | 'reponse_courte'
  options: string[]
  bonne_reponse: number | null
  reponse: string
  reponse_numerique: string
  tolerance: string
  unite: string
  explication: string
  matiere: string
  chapitre: string
  difficulte_estimee: number
}

function depuisQuestion(q: QuestionValidation): Formulaire {
  return {
    enonce: q.enonce,
    contexte: q.contexte,
    type: q.type,
    options: [...q.options],
    bonne_reponse: q.bonne_reponse,
    reponse: q.reponse,
    reponse_numerique:
      q.reponse_numerique != null ? String(q.reponse_numerique) : '',
    tolerance: String(q.tolerance),
    unite: q.unite,
    explication: q.explication,
    matiere: q.matiere,
    chapitre: q.chapitre,
    difficulte_estimee: q.difficulte_estimee,
  }
}

function nombre(v: string): number | null {
  const t = v.trim().replace(',', '.')
  if (!t) return null
  const n = Number(t)
  return Number.isFinite(n) ? n : NaN
}

/** Only the fields whose value differs from the question as loaded. */
function champsModifies(
  q: QuestionValidation,
  f: Formulaire
): Record<string, unknown> {
  const patch: Record<string, unknown> = {}
  const texte = [
    'enonce',
    'contexte',
    'reponse',
    'unite',
    'explication',
    'type',
    'matiere',
    'chapitre',
  ] as const
  for (const c of texte) if (f[c] !== q[c]) patch[c] = f[c]
  if (JSON.stringify(f.options) !== JSON.stringify(q.options))
    patch.options = f.options
  if (f.bonne_reponse !== q.bonne_reponse) patch.bonne_reponse = f.bonne_reponse
  const rn = nombre(f.reponse_numerique)
  if (rn !== q.reponse_numerique) patch.reponse_numerique = rn
  const tol = nombre(f.tolerance)
  if (tol !== null && tol !== q.tolerance) patch.tolerance = tol
  if (f.difficulte_estimee !== q.difficulte_estimee)
    patch.difficulte_estimee = f.difficulte_estimee
  return patch
}

function Edition({
  question: q,
  apresDecision,
}: {
  question: QuestionValidation
  apresDecision: () => void
}) {
  const queryClient = useQueryClient()
  const [f, setF] = useState<Formulaire>(() => depuisQuestion(q))
  const [commentaire, setCommentaire] = useState('')
  const chapitres = useChapitres(f.matiere)

  const maj = <K extends keyof Formulaire>(champ: K, valeur: Formulaire[K]) =>
    setF((old) => ({ ...old, [champ]: valeur }))

  const patch = useMemo(() => champsModifies(q, f), [q, f])
  const nbModifs = Object.keys(patch).length
  const nombreInvalide =
    Number.isNaN(nombre(f.reponse_numerique)) ||
    Number.isNaN(nombre(f.tolerance)) ||
    !f.chapitre

  const rafraichir = () => {
    queryClient.invalidateQueries({ queryKey: ['validation'] })
  }

  const enregistrer = useMutation({
    mutationFn: async () =>
      (
        await api.patch<QuestionValidation>(
          `/api/validation/questions/${encodeURIComponent(q.cle)}/`,
          { ...patch, commentaire }
        )
      ).data,
  })

  const decider = useMutation({
    mutationFn: async (decision: 'confirme' | 'rejete') => {
      if (decision === 'confirme' && nbModifs > 0)
        await enregistrer.mutateAsync()
      return (
        await api.post<QuestionValidation>(
          `/api/validation/questions/${encodeURIComponent(q.cle)}/decision/`,
          { decision, commentaire }
        )
      ).data
    },
    onSuccess: (_r, decision) => {
      toast.success(
        decision === 'confirme' ? 'Question confirmée.' : 'Question rejetée.'
      )
      rafraichir()
      apresDecision()
    },
  })

  const sauver = () =>
    enregistrer.mutate(undefined, {
      onSuccess: (maj) => {
        toast.success(
          `${nbModifs} correction${nbModifs > 1 ? 's' : ''} enregistrée${nbModifs > 1 ? 's' : ''}.`
        )
        setCommentaire('')
        queryClient.setQueryData(['validation', 'question', q.cle], maj)
        rafraichir()
      },
    })

  const occupe = enregistrer.isPending || decider.isPending
  const erreur = enregistrer.error ?? decider.error

  /* Options: edit, add, remove, reorder (bonne_reponse follows its option). */
  const setOption = (i: number, v: string) =>
    maj(
      'options',
      f.options.map((o, k) => (k === i ? v : o))
    )
  const ajouterOption = () => maj('options', [...f.options, ''])
  const supprimerOption = (i: number) =>
    setF((old) => ({
      ...old,
      options: old.options.filter((_, k) => k !== i),
      bonne_reponse:
        old.bonne_reponse === i
          ? null
          : old.bonne_reponse != null && old.bonne_reponse > i
            ? old.bonne_reponse - 1
            : old.bonne_reponse,
    }))
  const deplacerOption = (i: number, j: number) =>
    setF((old) => {
      const options = [...old.options]
      ;[options[i], options[j]] = [options[j], options[i]]
      const b = old.bonne_reponse
      return { ...old, options, bonne_reponse: b === i ? j : b === j ? i : b }
    })

  const chapitreSuggere = chapitres.data?.find(
    (c) => c.code === q.chapitre_suggere
  )

  return (
    <form
      className='space-y-5'
      onSubmit={(e) => {
        e.preventDefault()
        if (nbModifs > 0 && !nombreInvalide) sauver()
      }}
    >
      <ChampTexte
        id='contexte'
        label='Contexte (commun à plusieurs questions)'
        valeur={f.contexte}
        onChange={(v) => maj('contexte', v)}
        modifie={'contexte' in patch}
        lignes={3}
      />
      <ChampTexte
        id='enonce'
        label='Énoncé'
        valeur={f.enonce}
        onChange={(v) => maj('enonce', v)}
        modifie={'enonce' in patch}
        lignes={5}
      />

      <div className='grid grid-cols-2 gap-3 2xl:grid-cols-4'>
        <FiltreSelect
          label='Type'
          valeur={f.type}
          onChange={(v) => maj('type', v as Formulaire['type'])}
          options={[
            { valeur: 'qcm', libelle: 'QCM' },
            { valeur: 'reponse_courte', libelle: 'Réponse courte' },
          ]}
          tous={null}
        />
        <FiltreSelect
          label='Difficulté estimée'
          valeur={String(f.difficulte_estimee)}
          onChange={(v) => maj('difficulte_estimee', Number(v))}
          options={[1, 2, 3, 4, 5].map((d) => ({
            valeur: String(d),
            libelle: `${d} · ${LIBELLE_DIFFICULTE[d]}`,
          }))}
          tous={null}
        />
        <FiltreSelect
          label='Matière'
          valeur={f.matiere}
          onChange={(v) =>
            setF((old) => ({ ...old, matiere: v, chapitre: '' }))
          }
          options={['mathematiques', 'physique', 'chimie'].map((m) => ({
            valeur: m,
            libelle: LIBELLE_MATIERE[m],
          }))}
          tous={null}
        />
        <FiltreSelect
          label='Chapitre'
          valeur={f.chapitre}
          onChange={(v) => maj('chapitre', v)}
          options={(chapitres.data ?? []).map((c) => ({
            valeur: c.code,
            libelle: `${c.code} · ${c.nom}`,
          }))}
          tous={null}
        />
      </div>
      {q.chapitre_suggere && (
        <div className='-mt-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground'>
          <span>
            Classement automatique :{' '}
            <span className='font-medium text-foreground'>
              {q.chapitre_suggere}
              {chapitreSuggere ? ` · ${chapitreSuggere.nom}` : ''}
            </span>{' '}
            (confiance {pct(q.confiance_classement)})
          </span>
          {q.chapitre_suggere !== f.chapitre && chapitreSuggere && (
            <Button
              type='button'
              variant='outline'
              onClick={() => maj('chapitre', q.chapitre_suggere ?? f.chapitre)}
            >
              Appliquer la suggestion
            </Button>
          )}
        </div>
      )}

      {f.type === 'qcm' ? (
        <fieldset className='space-y-2'>
          <legend className='mb-1 flex items-center gap-2 text-sm font-medium'>
            Propositions
            {('options' in patch || 'bonne_reponse' in patch) && <Modifie />}
          </legend>
          {f.options.map((option, i) => (
            <div
              key={i}
              className={cn(
                'space-y-1 rounded-md border p-2',
                f.bonne_reponse === i &&
                  'border-emerald-600/60 bg-emerald-600/5'
              )}
            >
              <div className='flex items-start gap-2'>
                <label className='flex h-10 shrink-0 cursor-pointer items-center gap-1.5 text-sm font-semibold'>
                  <input
                    type='radio'
                    name='bonne_reponse'
                    checked={f.bonne_reponse === i}
                    onChange={() => maj('bonne_reponse', i)}
                    className='size-4 accent-emerald-600'
                    aria-label={`Proposition ${LETTRES[i]} est la bonne réponse`}
                  />
                  {LETTRES[i]}
                </label>
                <Textarea
                  value={option}
                  onChange={(e) => setOption(i, e.target.value)}
                  rows={1}
                  className='min-h-10 flex-1 font-mono text-sm'
                  aria-label={`Proposition ${LETTRES[i]}`}
                />
                <div className='flex shrink-0'>
                  <Button
                    type='button'
                    variant='ghost'
                    size='icon'
                    disabled={i === 0}
                    onClick={() => deplacerOption(i, i - 1)}
                    aria-label={`Monter la proposition ${LETTRES[i]}`}
                  >
                    <ArrowUp />
                  </Button>
                  <Button
                    type='button'
                    variant='ghost'
                    size='icon'
                    disabled={i === f.options.length - 1}
                    onClick={() => deplacerOption(i, i + 1)}
                    aria-label={`Descendre la proposition ${LETTRES[i]}`}
                  >
                    <ArrowDown />
                  </Button>
                  <Button
                    type='button'
                    variant='ghost'
                    size='icon'
                    disabled={f.options.length <= 2}
                    onClick={() => supprimerOption(i)}
                    aria-label={`Supprimer la proposition ${LETTRES[i]}`}
                  >
                    <Trash2 />
                  </Button>
                </div>
              </div>
              {option && <MathText texte={option} className='ps-12 text-sm' />}
            </div>
          ))}
          <div className='flex flex-wrap items-center gap-3'>
            <Button
              type='button'
              variant='outline'
              disabled={f.options.length >= 6}
              onClick={ajouterOption}
            >
              <Plus aria-hidden />
              Ajouter une proposition
            </Button>
            {f.bonne_reponse == null && (
              <span className='text-xs text-destructive'>
                Choisis la bonne proposition.
              </span>
            )}
          </div>
        </fieldset>
      ) : null}

      <div className='grid gap-3 sm:grid-cols-[minmax(0,1fr)_8rem_6rem_6rem]'>
        <div className='space-y-1'>
          <Label htmlFor='reponse' className='flex items-center gap-2'>
            Réponse attendue (LaTeX){'reponse' in patch && <Modifie />}
          </Label>
          <Input
            id='reponse'
            value={f.reponse}
            onChange={(e) => maj('reponse', e.target.value)}
            className='font-mono'
          />
        </div>
        <div className='space-y-1'>
          <Label
            htmlFor='reponse_numerique'
            className='flex items-center gap-2'
          >
            Valeur{'reponse_numerique' in patch && <Modifie />}
          </Label>
          <Input
            id='reponse_numerique'
            inputMode='decimal'
            value={f.reponse_numerique}
            onChange={(e) => maj('reponse_numerique', e.target.value)}
            aria-invalid={Number.isNaN(nombre(f.reponse_numerique))}
            className='tabular-nums'
          />
        </div>
        <div className='space-y-1'>
          <Label htmlFor='tolerance' className='flex items-center gap-2'>
            Tolérance{'tolerance' in patch && <Modifie />}
          </Label>
          <Input
            id='tolerance'
            inputMode='decimal'
            value={f.tolerance}
            onChange={(e) => maj('tolerance', e.target.value)}
            aria-invalid={Number.isNaN(nombre(f.tolerance))}
            className='tabular-nums'
          />
        </div>
        <div className='space-y-1'>
          <Label htmlFor='unite' className='flex items-center gap-2'>
            Unité{'unite' in patch && <Modifie />}
          </Label>
          <Input
            id='unite'
            value={f.unite}
            onChange={(e) => maj('unite', e.target.value)}
          />
        </div>
      </div>
      {f.reponse && (
        <div className='-mt-2 rounded-md bg-muted/50 px-3 py-2 text-sm'>
          <MathText texte={f.reponse} as='span' />{' '}
          {f.unite && (
            <MathText
              texte={f.unite}
              as='span'
              className='text-muted-foreground'
            />
          )}
        </div>
      )}

      <ChampTexte
        id='explication'
        label='Explication'
        valeur={f.explication}
        onChange={(v) => maj('explication', v)}
        modifie={'explication' in patch}
        lignes={4}
      />

      <div className='space-y-1'>
        <Label htmlFor='commentaire'>Commentaire (registre)</Label>
        <Input
          id='commentaire'
          value={commentaire}
          onChange={(e) => setCommentaire(e.target.value)}
          maxLength={1000}
          placeholder='Pourquoi cette correction ou cette décision ?'
        />
      </div>

      {erreur && (
        <p role='alert' className='text-sm text-destructive'>
          {messageErreur(erreur)}
        </p>
      )}

      <div className='sticky bottom-0 -mx-4 flex flex-wrap items-center justify-end gap-2 border-t bg-background px-4 py-3'>
        <span className='me-auto basis-full text-xs text-muted-foreground tabular-nums sm:basis-auto'>
          {nbModifs
            ? `${nbModifs} champ${nbModifs > 1 ? 's' : ''} modifié${nbModifs > 1 ? 's' : ''}`
            : 'Aucune modification'}
        </span>
        <Button
          type='button'
          variant='outline'
          disabled={occupe}
          onClick={() => decider.mutate('rejete')}
          className='text-destructive'
        >
          {decider.isPending && decider.variables === 'rejete' ? (
            <Loader2 className='animate-spin' />
          ) : (
            <X aria-hidden />
          )}
          Rejeter
        </Button>
        <Button
          type='submit'
          variant='outline'
          disabled={occupe || nbModifs === 0 || nombreInvalide}
        >
          {enregistrer.isPending && !decider.isPending ? (
            <Loader2 className='animate-spin' />
          ) : (
            <Save aria-hidden />
          )}
          Enregistrer les corrections
        </Button>
        <Button
          type='button'
          disabled={occupe || nombreInvalide}
          onClick={() => decider.mutate('confirme')}
          title={
            nbModifs
              ? 'Enregistre les corrections puis valide la question'
              : 'Valide la question'
          }
        >
          {decider.isPending && decider.variables === 'confirme' ? (
            <Loader2 className='animate-spin' />
          ) : (
            <Check aria-hidden />
          )}
          {nbModifs ? 'Enregistrer et confirmer' : 'Confirmer'}
        </Button>
      </div>
    </form>
  )
}

function Modifie() {
  return (
    <Badge
      variant='outline'
      className='h-5 border-amber-500/50 px-1.5 text-[10px] text-amber-700 dark:text-amber-400'
    >
      modifié
    </Badge>
  )
}

function ChampTexte({
  id,
  label,
  valeur,
  onChange,
  modifie,
  lignes,
}: {
  id: string
  label: string
  valeur: string
  onChange: (v: string) => void
  modifie: boolean
  lignes: number
}) {
  return (
    <div className='space-y-1'>
      <Label htmlFor={id} className='flex items-center gap-2'>
        {label}
        {modifie && <Modifie />}
      </Label>
      <Textarea
        id={id}
        value={valeur}
        onChange={(e) => onChange(e.target.value)}
        rows={lignes}
        className='font-mono text-sm'
      />
      {valeur.trim() && (
        <div
          className='rounded-md bg-muted/50 px-3 py-2 text-sm'
          aria-label={`Aperçu : ${label}`}
        >
          <MathText texte={valeur} />
        </div>
      )}
    </div>
  )
}
