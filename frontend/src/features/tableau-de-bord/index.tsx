import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import {
  Check,
  ClipboardCheck,
  Loader2,
  PlayCircle,
  Target,
  TrendingDown,
  TrendingUp,
} from 'lucide-react'
import { useReducedMotion } from 'motion/react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '@/lib/api'
import {
  LIBELLE_MATIERE,
  PORTEES,
  dateCourte,
  duree,
  jour,
  libelleNiveau,
  niveau,
  pourcent,
  signe,
} from '@/lib/libelles'
import type {
  BilanMatiere,
  MaitriseChapitre,
  Portee,
  Session,
  TableauDeBord as Donnees,
} from '@/lib/types'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { Apparition } from '@/components/mouvement/apparition'
import { Cascade } from '@/components/mouvement/cascade'
import { useDemarrerSession } from '@/features/quiz/api'
import { BarreNiveau, NiveauLisible } from './niveau'

/** Level detail per subject (θ history, mastery, diagnostic, recent sessions). */
export function DetailNiveau() {
  const requete = useQuery({
    queryKey: ['tableau-de-bord'],
    queryFn: async () => (await api.get<Donnees>('/api/tableau-de-bord/')).data,
  })

  return requete.isPending ? (
    <Chargement lignes={5} />
  ) : requete.isError ? (
    <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
  ) : (
    <div className='space-y-6'>
      <Contenu donnees={requete.data} />
    </div>
  )
}

function Contenu({ donnees }: { donnees: Donnees }) {
  const nouveau =
    donnees.sessions_recentes.length === 0 &&
    PORTEES.every((p) => (donnees.matieres[p.id]?.reponses ?? 0) === 0)

  if (nouveau) return <Bienvenue donnees={donnees} />

  const porteeInitiale: Portee =
    (donnees.matieres['mathematiques']?.reponses ?? 0) > 0 ||
    (donnees.matieres['physique-chimie']?.reponses ?? 0) === 0
      ? 'mathematiques'
      : 'physique-chimie'

  return (
    <>
      <Tabs defaultValue={porteeInitiale} className='gap-4'>
        <TabsList className='w-full sm:w-fit'>
          {PORTEES.map((p) => (
            <TabsTrigger key={p.id} value={p.id} className='px-4'>
              {p.libelle}
            </TabsTrigger>
          ))}
        </TabsList>
        {PORTEES.map((p) => (
          <TabsContent key={p.id} value={p.id}>
            <BilanPortee portee={p.id} bilan={donnees.matieres[p.id]} />
          </TabsContent>
        ))}
      </Tabs>
      <SessionsRecentes sessions={donnees.sessions_recentes} />
    </>
  )
}

function Bienvenue({ donnees }: { donnees: Donnees }) {
  const demarrer = useDemarrerSession()
  // Une matière sans formes diagnostiques (banque encore trop petite) n'en propose pas.
  const disponibles = PORTEES.filter(
    (p) => donnees.matieres[p.id]?.diagnostic.prochaine_forme
  )
  return (
    <Vide
      icone={ClipboardCheck}
      titre='Commence par le test diagnostique'
      action={
        <div className='flex flex-wrap justify-center gap-2'>
          {disponibles.map((p) => (
            <Button
              key={p.id}
              variant={p.id === 'mathematiques' ? 'default' : 'outline'}
              disabled={demarrer.isPending}
              onClick={() =>
                demarrer.mutate({ mode: 'diagnostic', matiere: p.id })
              }
            >
              {demarrer.isPending && demarrer.variables?.matiere === p.id ? (
                <Loader2 className='animate-spin' />
              ) : (
                <PlayCircle aria-hidden />
              )}
              Diagnostic {p.libelle.toLowerCase()}
            </Button>
          ))}
        </div>
      }
    >
      Une série fixe de questions d'annales mesure ton niveau de départ par
      matière. Ton tableau de bord se remplira ensuite à chaque quiz.
    </Vide>
  )
}

function BilanPortee({
  portee,
  bilan,
}: {
  portee: Portee
  bilan?: BilanMatiere
}) {
  const demarrer = useDemarrerSession()
  if (!bilan) return null

  if (bilan.reponses === 0 && bilan.theta == null) {
    return (
      <Vide
        icone={ClipboardCheck}
        titre={`Pas encore de réponse en ${LIBELLE_MATIERE[portee].toLowerCase()}`}
        action={
          bilan.diagnostic.prochaine_forme ? (
            <Button
              disabled={demarrer.isPending}
              onClick={() =>
                demarrer.mutate({ mode: 'diagnostic', matiere: portee })
              }
            >
              {demarrer.isPending ? (
                <Loader2 className='animate-spin' />
              ) : (
                <PlayCircle aria-hidden />
              )}
              Commencer le test diagnostique
            </Button>
          ) : null
        }
      >
        Commence par le test diagnostique pour situer ton niveau.
      </Vide>
    )
  }

  const forces = repartirForces(bilan.points_forts, bilan.points_faibles)

  return (
    <Cascade pas={0.04} className='grid grid-cols-1 gap-4 lg:grid-cols-3'>
      <Carte titre='Niveau actuel'>
        {bilan.theta != null ? (
          <NiveauLisible theta={bilan.theta} se={bilan.se} />
        ) : (
          <p className='text-sm text-muted-foreground'>
            Termine un quiz pour obtenir une estimation.
          </p>
        )}
      </Carte>

      <Diagnostic portee={portee} bilan={bilan} />

      <Carte titre='Statistiques'>
        <dl className='grid grid-cols-2 gap-x-4 gap-y-3 text-sm'>
          <Stat libelle='Réponses' valeur={String(bilan.reponses)} />
          <Stat
            libelle='Taux de réussite'
            valeur={pourcent(bilan.taux_reussite, 1)}
          />
          <Stat
            libelle='« Je ne sais pas »'
            valeur={String(bilan.sans_reponse)}
          />
          <Stat libelle='Temps moyen' valeur={duree(bilan.temps_moyen_ms)} />
        </dl>
      </Carte>

      <Carte titre='Évolution du niveau' className='lg:col-span-2'>
        <Historique bilan={bilan} />
      </Carte>

      <Recommandation portee={portee} bilan={bilan} />

      <Carte titre='Maîtrise par chapitre' className='lg:col-span-2'>
        <Chapitres chapitres={bilan.chapitres} />
      </Carte>

      <Carte titre='Forces et faiblesses' classNameContenu='space-y-4'>
        <ListeCourte
          titre='Points forts'
          icone={TrendingUp}
          ton='juste'
          chapitres={forces.forts}
        />
        <ListeCourte
          titre='À travailler'
          icone={TrendingDown}
          ton='faux'
          chapitres={forces.faibles}
        />
      </Carte>
    </Cascade>
  )
}

/** One card of the grid; follows the parent <Cascade> stagger. */
function Carte({
  titre,
  className,
  classNameContenu,
  children,
}: {
  titre: string
  className?: string
  classNameContenu?: string
  children: React.ReactNode
}) {
  return (
    <Apparition className={className}>
      <Card className='h-full rounded-xl'>
        <CardHeader>
          <CardTitle className='text-sm font-semibold'>{titre}</CardTitle>
        </CardHeader>
        <CardContent className={classNameContenu}>{children}</CardContent>
      </Card>
    </Apparition>
  )
}

function Stat({ libelle, valeur }: { libelle: string; valeur: string }) {
  return (
    <div>
      <dt className='text-xs text-muted-foreground'>{libelle}</dt>
      <dd className='font-manrope text-lg font-bold tabular-nums'>{valeur}</dd>
    </div>
  )
}

function Diagnostic({
  portee,
  bilan,
}: {
  portee: Portee
  bilan: BilanMatiere
}) {
  const demarrer = useDemarrerSession()
  const { faits, prochaine_forme, gain } = bilan.diagnostic
  return (
    <Carte titre='Test diagnostique' classNameContenu='space-y-3 text-sm'>
      <div className='flex gap-2'>
        {['A', 'B'].map((f) => (
          <Badge
            key={f}
            variant='outline'
            className={cn(
              faits.includes(f)
                ? 'border-juste/50 bg-juste-surface text-juste-texte'
                : 'border-dashed text-muted-foreground'
            )}
          >
            {faits.includes(f) && <Check aria-hidden />}
            Forme {f} {faits.includes(f) ? 'faite' : 'à faire'}
          </Badge>
        ))}
      </div>
      {gain ? (
        <dl className='grid grid-cols-3 gap-2'>
          <Stat libelle='Initial' valeur={pourcent(gain.initial)} />
          <Stat libelle='Final' valeur={pourcent(gain.final)} />
          <Stat
            libelle='Gain'
            valeur={`${signe(gain.gain)} pts`.replace('.', ',')}
          />
          <div className='col-span-3 text-xs text-muted-foreground tabular-nums'>
            Gain normalisé de Hake :{' '}
            <span className='font-medium text-foreground'>
              {gain.hake != null ? gain.hake.toFixed(2).replace('.', ',') : '—'}
            </span>
          </div>
        </dl>
      ) : (
        <p className='text-muted-foreground'>
          {faits.length === 0
            ? 'Le premier test mesure ton niveau de départ.'
            : 'Repasse le test avec l’autre forme pour mesurer ta progression.'}
        </p>
      )}
      {prochaine_forme && (
        <Button
          variant={faits.length === 0 ? 'default' : 'outline'}
          className='w-full sm:w-auto'
          disabled={demarrer.isPending}
          onClick={() =>
            demarrer.mutate({ mode: 'diagnostic', matiere: portee })
          }
        >
          {demarrer.isPending ? (
            <Loader2 className='animate-spin' />
          ) : (
            <ClipboardCheck aria-hidden />
          )}
          Passer la forme {prochaine_forme}
        </Button>
      )}
    </Carte>
  )
}

function Historique({ bilan }: { bilan: BilanMatiere }) {
  const reduit = useReducedMotion()
  const points = bilan.historique.map((p) => ({
    date: p.date,
    niveau: niveau(p.theta),
    bas: niveau(p.theta - p.se),
    haut: niveau(p.theta + p.se),
  }))
  if (points.length < 2)
    return (
      <p className='py-8 text-center text-sm text-pretty text-muted-foreground'>
        La courbe apparaîtra après ton deuxième quiz terminé.
      </p>
    )
  return (
    <div
      className='h-56 w-full'
      role='img'
      aria-label='Évolution du niveau sur 100'
    >
      <ResponsiveContainer width='100%' height='100%'>
        <LineChart
          data={points}
          margin={{ top: 8, right: 8, left: -20, bottom: 0 }}
        >
          <CartesianGrid
            strokeDasharray='3 3'
            stroke='var(--border)'
            vertical={false}
          />
          <XAxis
            dataKey='date'
            tickFormatter={jour}
            tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
            tickLine={false}
            axisLine={false}
            minTickGap={24}
          />
          <YAxis
            domain={[0, 100]}
            ticks={[0, 25, 50, 75, 100]}
            tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            contentStyle={{
              background: 'var(--popover)',
              border: '1px solid var(--border)',
              borderRadius: 6,
              fontSize: 12,
              color: 'var(--popover-foreground)',
            }}
            labelFormatter={(v) => dateCourte(String(v))}
            formatter={(v) => [
              `${v} / 100 · ${libelleNiveau(Number(v))}`,
              'Niveau',
            ]}
          />
          <Line
            type='monotone'
            dataKey='niveau'
            stroke='var(--chart-2)'
            strokeWidth={2.5}
            strokeLinecap='round'
            dot={{ r: 3, fill: 'var(--chart-2)', stroke: 'var(--card)' }}
            activeDot={{ r: 5, fill: 'var(--chart-2)', stroke: 'var(--card)' }}
            isAnimationActive={!reduit}
            animationDuration={700}
            animationEasing='ease-out'
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function Recommandation({
  portee,
  bilan,
}: {
  portee: Portee
  bilan: BilanMatiere
}) {
  const demarrer = useDemarrerSession()
  const reco = bilan.recommandation
  return (
    <Carte titre='Chapitre recommandé' classNameContenu='space-y-3'>
      {reco ? (
        <>
          <div>
            <div className='font-medium'>{reco.nom}</div>
            <div className='text-xs text-muted-foreground tabular-nums'>
              {reco.code}
              {reco.theta != null && ` · niveau ${niveau(reco.theta)} / 100`}
              {reco.n ? ` · ${reco.justes ?? 0} / ${reco.n} justes` : ''}
            </div>
          </div>
          <Button
            className='w-full'
            disabled={demarrer.isPending}
            onClick={() =>
              demarrer.mutate({
                mode: 'chapitre',
                matiere: portee,
                chapitre: reco.code,
              })
            }
          >
            {demarrer.isPending ? (
              <Loader2 className='animate-spin' />
            ) : (
              <Target aria-hidden />
            )}
            S'entraîner
          </Button>
        </>
      ) : (
        <p className='text-sm text-muted-foreground'>
          Pas encore assez de réponses pour recommander un chapitre.
        </p>
      )}
    </Carte>
  )
}

function Chapitres({ chapitres }: { chapitres: MaitriseChapitre[] }) {
  if (!chapitres.length)
    return (
      <p className='text-sm text-muted-foreground'>Aucun chapitre travaillé.</p>
    )
  return (
    <ul className='divide-y'>
      {chapitres.map((c) => {
        const v = c.theta != null ? niveau(c.theta) : null
        return (
          <li
            key={c.code}
            className='grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 py-2 sm:grid-cols-[minmax(0,1fr)_8rem_5rem]'
          >
            <div className='min-w-0 text-sm'>
              <span className='me-2 text-xs text-muted-foreground tabular-nums'>
                {c.code}
              </span>
              {c.nom}
            </div>
            <div className='col-span-2 sm:col-span-1 sm:col-start-2 sm:row-start-1'>
              {v != null ? (
                <BarreNiveau valeur={v} />
              ) : (
                <span className='text-xs text-muted-foreground'>
                  non estimé
                </span>
              )}
            </div>
            <div className='col-start-2 row-start-1 text-end text-xs text-muted-foreground tabular-nums sm:col-start-3'>
              {v != null && (
                <span className='font-medium text-foreground'>{v}</span>
              )}
              {c.n ? ` · ${c.justes ?? 0}/${c.n}` : ''}
            </div>
          </li>
        )
      })}
    </ul>
  )
}

/**
 * The API sends the top 3 and the bottom 3 of the same ranking, so with fewer
 * than six chapters a chapter shows up as both a strength and a weakness.
 * Each chapter goes in one list only: the better half are strengths.
 */
function repartirForces(
  forts: MaitriseChapitre[],
  faibles: MaitriseChapitre[]
): { forts: MaitriseChapitre[]; faibles: MaitriseChapitre[] } {
  const parCode = new Map([...forts, ...faibles].map((c) => [c.code, c]))
  const tous = [...parCode.values()].sort(
    (a, b) => (b.theta ?? -Infinity) - (a.theta ?? -Infinity)
  )
  const moitie = Math.ceil(tous.length / 2)
  return {
    forts: tous.slice(0, Math.min(3, moitie)),
    faibles: tous.slice(moitie).reverse().slice(0, 3),
  }
}

function ListeCourte({
  titre,
  icone: Icone,
  ton,
  chapitres,
}: {
  titre: string
  icone: React.ElementType
  ton: 'juste' | 'faux'
  chapitres: MaitriseChapitre[]
}) {
  return (
    <div>
      <div
        className={cn(
          'mb-1.5 flex items-center gap-1.5 text-xs font-semibold',
          ton === 'juste' ? 'text-juste-texte' : 'text-faux-texte'
        )}
      >
        <Icone className='size-3.5' aria-hidden />
        {titre}
      </div>
      {chapitres.length ? (
        <ul className='space-y-1 text-sm'>
          {chapitres.map((c) => (
            <li
              key={c.code}
              className='flex min-h-7 items-center justify-between gap-2'
            >
              <span className='truncate'>{c.nom}</span>
              {c.theta != null && (
                <span className='shrink-0 text-muted-foreground tabular-nums'>
                  {niveau(c.theta)}
                </span>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className='text-sm text-muted-foreground'>—</p>
      )}
    </div>
  )
}

function SessionsRecentes({ sessions }: { sessions: Session[] }) {
  return (
    <section aria-labelledby='sessions-recentes' className='space-y-2'>
      <h2 id='sessions-recentes' className='text-sm font-semibold'>
        Sessions récentes
      </h2>
      {sessions.length === 0 ? (
        <p className='text-sm text-muted-foreground'>Aucune session.</p>
      ) : (
        <ul className='divide-y overflow-hidden rounded-xl border bg-card'>
          {sessions.map((s) => (
            <li key={s.id}>
              <Link
                to='/quiz/$id'
                params={{ id: String(s.id) }}
                className='flex min-h-12 pression flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-sm hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none focus-visible:ring-inset'
              >
                <span className='font-medium'>{s.mode_libelle}</span>
                <span className='text-muted-foreground'>
                  {LIBELLE_MATIERE[s.matiere] ?? s.matiere}
                  {s.forme && ` · forme ${s.forme}`}
                  {s.concours && ` · ${s.concours}`}
                </span>
                <span className='ms-auto flex items-center gap-3 tabular-nums'>
                  <span className='text-xs text-muted-foreground'>
                    {dateCourte(s.debut)}
                  </span>
                  {s.termine && s.abandonnee && s.mode !== 'concours_blanc' ? (
                    <span className='w-24 text-end text-xs text-muted-foreground'>
                      Abandonnée
                    </span>
                  ) : s.termine ? (
                    <span className='w-24 text-end'>
                      {pourcent(s.score)}
                      {s.score_bareme != null && (
                        <span className='text-xs text-muted-foreground'>
                          {' '}
                          · {signe(s.score_bareme)}
                        </span>
                      )}
                    </span>
                  ) : (
                    <Badge className='w-24 justify-center'>Reprendre</Badge>
                  )}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
