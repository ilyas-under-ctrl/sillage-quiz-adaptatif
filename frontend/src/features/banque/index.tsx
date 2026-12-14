import { useEffect, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import {
  ChevronLeft,
  ChevronRight,
  CircleX,
  FilterX,
  Image as ImageIcon,
  Search,
  SearchX,
  Star,
} from 'lucide-react'
import { motion } from 'motion/react'
import { api } from '@/lib/api'
import { LIBELLE_DIFFICULTE, LIBELLE_TYPE } from '@/lib/libelles'
import type { Page, QuestionPublique } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { FiltreSelect } from '@/components/filtre-select'
import { Main } from '@/components/layout/main'
import { MathText } from '@/components/math-text'
import { NombreAnime } from '@/components/mouvement/nombre-anime'
import {
  PAS_CASCADE,
  variantesApparition,
} from '@/components/mouvement/reglages'
import { useClesFavoris, useFavoris } from '@/features/etudiant/api'
import { BoutonFavori } from '@/features/etudiant/favori'
import { PageHeader } from '@/features/etudiant/page-header'
import { useChapitres } from '@/features/quiz/api'

const PAR_PAGE = 25

/** Rows that rise in on arrival: about one phone screenful, the rest just appear. */
const LIGNES_ANIMEES = 8

const MATIERES = [
  { valeur: 'mathematiques', libelle: 'Mathématiques' },
  { valeur: 'physique-chimie', libelle: 'Physique-chimie' },
  { valeur: 'physique', libelle: 'Physique' },
  { valeur: 'chimie', libelle: 'Chimie' },
]

const ANNEES = Array.from({ length: 2025 - 2008 + 1 }, (_, i) =>
  String(2025 - i)
)

export function Banque() {
  const filtres = useSearch({ from: '/_authenticated/_etudiant/banque/' })
  const navigate = useNavigate({ from: '/banque/' })
  const page = filtres.page ?? 1

  const changer = (patch: Partial<typeof filtres>) =>
    navigate({
      search: (s) => {
        const suivant = { ...s, ...patch, page: undefined }
        if ('matiere' in patch) suivant.chapitre = undefined
        return suivant
      },
      replace: true,
    })

  const [recherche, setRecherche] = useState(filtres.recherche ?? '')
  useEffect(() => {
    const t = setTimeout(() => {
      const v = recherche.trim() || undefined
      if (v !== filtres.recherche) changer({ recherche: v })
    }, 350)
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recherche])

  const chapitres = useChapitres(filtres.matiere || undefined)

  const { favoris: _favoris, ...parametres } = filtres
  const requeteBanque = useQuery({
    queryKey: ['banque', parametres],
    queryFn: async () =>
      (
        await api.get<Page<QuestionPublique>>('/api/questions/', {
          params: parametres,
        })
      ).data,
    placeholderData: keepPreviousData,
    enabled: !filtres.favoris,
  })
  const favoris = useFavoris()
  const clesFavoris = useClesFavoris()
  const source = filtres.favoris ? favoris : requeteBanque
  const donnees: Page<QuestionPublique> | undefined = filtres.favoris
    ? favoris.data && {
        count: favoris.data.length,
        next: null,
        previous: null,
        results: favoris.data,
      }
    : requeteBanque.data

  const nbPages = donnees ? Math.max(1, Math.ceil(donnees.count / PAR_PAGE)) : 1
  const actifs = Object.entries(filtres).some(
    ([k, v]) => k !== 'page' && v !== undefined
  )
  const actifsHorsErreurs = Object.entries(filtres).some(
    ([k, v]) => k !== 'page' && k !== 'erreurs' && v !== undefined
  )

  return (
    <>
      <PageHeader titre='Banque de questions' />
      <Main className='space-y-4'>
        <section aria-label='Filtres' className='space-y-3'>
          <div className='flex flex-col gap-2 sm:flex-row sm:items-center'>
            <div className='relative min-w-0 flex-1'>
              <Label htmlFor='recherche' className='sr-only'>
                Recherche
              </Label>
              <Search
                className='pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground'
                aria-hidden
              />
              <Input
                id='recherche'
                type='search'
                value={recherche}
                onChange={(e) => setRecherche(e.target.value)}
                placeholder='Chercher un mot de l’énoncé…'
                className='ps-9'
              />
            </div>
            <div className='flex shrink-0 gap-2'>
              <Button
                type='button'
                variant={filtres.favoris ? 'default' : 'outline'}
                className='h-10 flex-1 sm:flex-none'
                aria-pressed={!!filtres.favoris}
                onClick={() =>
                  navigate({
                    search: (s) => ({
                      ...s,
                      favoris: s.favoris ? undefined : true,
                      erreurs: undefined,
                      page: undefined,
                    }),
                    replace: true,
                  })
                }
              >
                <Star
                  className={filtres.favoris ? 'fill-current' : undefined}
                  aria-hidden
                />
                Favoris
              </Button>
              <Button
                type='button'
                variant={filtres.erreurs ? 'default' : 'outline'}
                className='h-10 flex-1 sm:flex-none'
                aria-pressed={!!filtres.erreurs}
                onClick={() =>
                  navigate({
                    search: (s) => ({
                      ...s,
                      erreurs: s.erreurs ? undefined : true,
                      favoris: undefined,
                      page: undefined,
                    }),
                    replace: true,
                  })
                }
              >
                <CircleX aria-hidden />
                Mes erreurs
              </Button>
            </div>
          </div>
          <div className='grid grid-cols-2 gap-x-3 gap-y-2.5 sm:grid-cols-3 lg:grid-cols-6'>
            <FiltreSelect
              label='Matière'
              valeur={filtres.matiere ?? ''}
              onChange={(v) => changer({ matiere: v || undefined })}
              options={MATIERES}
              tous='Toutes'
            />
            <FiltreSelect
              label='Concours'
              valeur={filtres.concours ?? ''}
              onChange={(v) =>
                changer({
                  concours: (v || undefined) as 'ENSA' | 'ENSAM' | undefined,
                })
              }
              options={[
                { valeur: 'ENSA', libelle: 'ENSA' },
                { valeur: 'ENSAM', libelle: 'ENSAM' },
              ]}
            />
            <FiltreSelect
              label='Chapitre'
              valeur={filtres.chapitre ?? ''}
              onChange={(v) => changer({ chapitre: v || undefined })}
              options={(chapitres.data ?? []).map((c) => ({
                valeur: c.code,
                libelle: `${c.code} · ${c.nom}`,
                disabled: !c.nb_questions,
              }))}
              className='col-span-2 sm:col-span-1'
            />
            <FiltreSelect
              label='Année'
              valeur={filtres.annee ? String(filtres.annee) : ''}
              onChange={(v) => changer({ annee: v ? Number(v) : undefined })}
              options={ANNEES.map((a) => ({ valeur: a, libelle: a }))}
              tous='Toutes'
            />
            <FiltreSelect
              label='Difficulté'
              valeur={filtres.difficulte ? String(filtres.difficulte) : ''}
              onChange={(v) =>
                changer({ difficulte: v ? Number(v) : undefined })
              }
              options={[1, 2, 3, 4, 5].map((d) => ({
                valeur: String(d),
                libelle: `${d} · ${LIBELLE_DIFFICULTE[d]}`,
              }))}
              tous='Toutes'
            />
            <FiltreSelect
              label='Type'
              valeur={filtres.type ?? ''}
              onChange={(v) =>
                changer({
                  type: (v || undefined) as
                    | 'qcm'
                    | 'reponse_courte'
                    | undefined,
                })
              }
              options={[
                { valeur: 'qcm', libelle: 'QCM' },
                { valeur: 'reponse_courte', libelle: 'Réponse courte' },
              ]}
              className='col-span-2 sm:col-span-1'
            />
          </div>
        </section>

        <div className='flex min-h-10 items-center justify-between gap-2 border-t pt-3 text-sm'>
          <span
            className='font-medium text-muted-foreground tabular-nums'
            aria-live='polite'
          >
            {donnees && (
              <>
                <NombreAnime value={donnees.count} duree={0.5} /> question
                {donnees.count > 1 ? 's' : ''}
              </>
            )}
          </span>
          {actifs && (
            <Button
              variant='ghost'
              className='h-10 text-muted-foreground hover:text-foreground'
              onClick={() => {
                setRecherche('')
                navigate({ search: {}, replace: true })
              }}
            >
              <FilterX aria-hidden />
              Effacer les filtres
            </Button>
          )}
        </div>

        {source.isPending ? (
          <Chargement lignes={6} />
        ) : source.isError ? (
          <Erreur erreur={source.error} reessayer={() => source.refetch()} />
        ) : !donnees ? null : donnees.results.length === 0 ? (
          filtres.favoris ? (
            <Vide icone={Star} titre='Aucun favori pour le moment'>
              Touche l’étoile d’une question pour la retrouver ici.
            </Vide>
          ) : filtres.erreurs && !actifsHorsErreurs ? (
            <Vide icone={CircleX} titre='Aucune erreur à reprendre'>
              Les questions ratées ou passées avec « Je ne sais pas »
              apparaissent ici, jusqu’à ce que tu y répondes juste.
            </Vide>
          ) : (
            <Vide icone={SearchX} titre='Aucune question ne correspond'>
              Élargis les filtres ou change la recherche.
            </Vide>
          )
        ) : (
          <ul
            className='divide-y overflow-hidden rounded-lg border bg-card transition-opacity duration-200 data-[chargement=true]:opacity-60'
            data-chargement={
              !filtres.favoris && requeteBanque.isPlaceholderData
            }
          >
            {donnees.results.map((q, i) => (
              <motion.li
                key={q.cle}
                className='flex items-start gap-1 pe-1'
                variants={variantesApparition}
                initial={i < LIGNES_ANIMEES ? 'cache' : false}
                animate='visible'
                custom={i * PAS_CASCADE}
              >
                <Link
                  to='/banque/$cle'
                  params={{ cle: q.cle }}
                  className='group block min-w-0 flex-1 px-4 py-3.5 transition-colors duration-150 hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-none focus-visible:ring-inset'
                >
                  <div className='mb-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground'>
                    <Badge
                      variant='outline'
                      className='font-semibold text-foreground tabular-nums'
                    >
                      {q.concours} {q.annee}
                    </Badge>
                    <span className='min-w-0 truncate'>{q.chapitre_nom}</span>
                    <span aria-hidden>·</span>
                    <span>{LIBELLE_TYPE[q.type]}</span>
                    <span aria-hidden>·</span>
                    <Difficulte valeur={q.difficulte_estimee} />
                    {q.figure_url && (
                      <ImageIcon
                        className='size-3.5'
                        aria-label='Avec figure'
                      />
                    )}
                  </div>
                  <MathText
                    texte={q.enonce}
                    className='line-clamp-3 text-sm text-pretty text-foreground'
                  />
                </Link>
                <BoutonFavori
                  cle={q.cle}
                  favori={q.favori ?? clesFavoris.has(q.cle)}
                  className='mt-2'
                />
              </motion.li>
            ))}
          </ul>
        )}

        {!filtres.favoris && donnees && nbPages > 1 && (
          <nav
            aria-label='Pagination'
            className='flex items-center justify-center gap-2'
          >
            <Button
              variant='outline'
              size='icon'
              disabled={page <= 1}
              onClick={() =>
                navigate({ search: (s) => ({ ...s, page: page - 1 }) })
              }
              aria-label='Page précédente'
            >
              <ChevronLeft aria-hidden />
            </Button>
            <span className='min-w-24 text-center text-sm font-medium text-muted-foreground tabular-nums'>
              Page <span className='text-foreground'>{page}</span> / {nbPages}
            </span>
            <Button
              variant='outline'
              size='icon'
              disabled={!donnees?.next}
              onClick={() =>
                navigate({ search: (s) => ({ ...s, page: page + 1 }) })
              }
              aria-label='Page suivante'
            >
              <ChevronRight aria-hidden />
            </Button>
          </nav>
        )}
      </Main>
    </>
  )
}

/** Five dots, filled up to the estimated difficulty, plus the readable score. */
function Difficulte({ valeur }: { valeur: number }) {
  const pleins = Math.round(valeur)
  return (
    <span className='inline-flex items-center gap-1.5'>
      <span aria-hidden className='inline-flex gap-0.5'>
        {[1, 2, 3, 4, 5].map((n) => (
          <span
            key={n}
            className={cn(
              'size-1.5 rounded-full',
              n <= pleins ? 'bg-primary' : 'bg-muted-foreground/25'
            )}
          />
        ))}
      </span>
      <span className='tabular-nums'>
        <span className='sr-only'>difficulté </span>
        {valeur}/5
      </span>
    </span>
  )
}
