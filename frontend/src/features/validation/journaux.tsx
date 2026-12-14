import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Bot, Flag, ScrollText } from 'lucide-react'
import { api } from '@/lib/api'
import { dateCourte, pourcent } from '@/lib/libelles'
import type { CorrectionRegistre, DecisionIA, Signalement } from '@/lib/types'
import { Badge } from '@/components/ui/badge'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Chargement, Erreur, Vide } from '@/components/etats'
import { Main } from '@/components/layout/main'

/** Arbitrary JSON value from the registre, shown as compact text. */
function valeurLisible(v: unknown): string {
  if (v == null || v === '') return '—'
  if (typeof v === 'string') return v
  if (typeof v === 'number' || typeof v === 'boolean') return String(v)
  if (v && typeof v === 'object' && !Array.isArray(v)) {
    const entrees = Object.entries(v as Record<string, unknown>)
    if (entrees.length === 1)
      return `${entrees[0][0]} : ${valeurLisible(entrees[0][1])}`
  }
  try {
    return JSON.stringify(v)
  } catch {
    return String(v)
  }
}

function Valeur({ v }: { v: unknown }) {
  const texte = valeurLisible(v)
  return (
    <span className='line-clamp-3 font-mono text-xs break-all' title={texte}>
      {texte}
    </span>
  )
}

function LienQuestion({ cle }: { cle: string }) {
  return (
    <Link
      to='/validation/$cle'
      params={{ cle }}
      search={{ statut: 'tous' }}
      className='font-mono text-xs underline-offset-4 hover:underline'
    >
      {cle}
    </Link>
  )
}

const DECISIONS: Record<string, { libelle: string; classe: string }> = {
  confirme: {
    libelle: 'Confirmée',
    classe: 'border-emerald-600/50 text-emerald-700 dark:text-emerald-400',
  },
  corrige: {
    libelle: 'Corrigée',
    classe: 'border-amber-500/50 text-amber-700 dark:text-amber-400',
  },
  rejete: {
    libelle: 'Rejetée',
    classe: 'border-red-600/50 text-red-700 dark:text-red-400',
  },
}

export function Registre() {
  const requete = useQuery({
    queryKey: ['validation', 'registre'],
    queryFn: async () =>
      (await api.get<CorrectionRegistre[]>('/api/validation/registre/')).data,
  })
  return (
    <Main fluid className='space-y-3'>
      {requete.isPending ? (
        <Chargement lignes={6} />
      ) : requete.isError ? (
        <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
      ) : requete.data.length === 0 ? (
        <Vide icone={ScrollText} titre='Registre vide'>
          Chaque correction, confirmation ou rejet apparaîtra ici.
        </Vide>
      ) : (
        <>
          <p className='text-sm text-muted-foreground tabular-nums'>
            {requete.data.length} décision{requete.data.length > 1 ? 's' : ''}{' '}
            (200 dernières)
          </p>
          <div className='rounded-md border'>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Date</TableHead>
                  <TableHead>Question</TableHead>
                  <TableHead>Décision</TableHead>
                  <TableHead>Champ</TableHead>
                  <TableHead className='min-w-48'>Proposé</TableHead>
                  <TableHead className='min-w-48'>Corrigé</TableHead>
                  <TableHead>Source</TableHead>
                  <TableHead className='text-end'>Confiance</TableHead>
                  <TableHead>Validateur</TableHead>
                  <TableHead className='min-w-40'>Commentaire</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {requete.data.map((c) => {
                  const d = DECISIONS[c.decision]
                  return (
                    <TableRow key={c.id} className='align-top'>
                      <TableCell className='text-xs whitespace-nowrap text-muted-foreground tabular-nums'>
                        {dateCourte(c.date)}
                      </TableCell>
                      <TableCell>
                        <LienQuestion cle={c.question} />
                      </TableCell>
                      <TableCell>
                        <Badge variant='outline' className={d?.classe}>
                          {d?.libelle ?? c.decision}
                        </Badge>
                      </TableCell>
                      <TableCell className='font-mono text-xs'>
                        {c.champ || '—'}
                      </TableCell>
                      <TableCell className='max-w-72 whitespace-normal'>
                        <Valeur v={c.valeur_proposee} />
                      </TableCell>
                      <TableCell className='max-w-72 whitespace-normal'>
                        <Valeur v={c.valeur_corrigee} />
                      </TableCell>
                      <TableCell className='text-xs'>
                        {c.source_decision}
                      </TableCell>
                      <TableCell className='text-end text-xs tabular-nums'>
                        {pourcent(
                          c.confiance != null ? c.confiance * 100 : null
                        )}
                      </TableCell>
                      <TableCell className='text-xs'>{c.validateur}</TableCell>
                      <TableCell className='max-w-64 text-xs whitespace-normal'>
                        {c.commentaire || '—'}
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          </div>
        </>
      )}
    </Main>
  )
}

export function Signalements() {
  const requete = useQuery({
    queryKey: ['validation', 'signalements'],
    queryFn: async () =>
      (await api.get<Signalement[]>('/api/validation/signalements/')).data,
  })
  return (
    <Main className='space-y-3'>
      {requete.isPending ? (
        <Chargement lignes={4} />
      ) : requete.isError ? (
        <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
      ) : requete.data.length === 0 ? (
        <Vide icone={Flag} titre='Aucun signalement ouvert'>
          Les erreurs signalées par les candidats apparaîtront ici. Confirmer ou
          rejeter une question clôt ses signalements.
        </Vide>
      ) : (
        <ul className='divide-y rounded-md border'>
          {requete.data.map((s) => (
            <li key={s.id} className='space-y-1 px-3 py-3'>
              <div className='flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground'>
                <Link
                  to='/validation/$cle'
                  params={{ cle: s.question }}
                  search={{ statut: 'tous', filtre: 'signalees' }}
                  className='font-mono text-foreground underline-offset-4 hover:underline'
                >
                  {s.question}
                </Link>
                <span>{s.utilisateur}</span>
                <span className='tabular-nums'>{dateCourte(s.cree_le)}</span>
              </div>
              <p className='text-sm whitespace-pre-wrap'>{s.message}</p>
            </li>
          ))}
        </ul>
      )}
    </Main>
  )
}

function nombre(v: number | null | undefined, decimales = 2) {
  return v == null ? '—' : v.toFixed(decimales).replace('.', ',')
}

export function DecisionsIA() {
  const requete = useQuery({
    queryKey: ['validation', 'decisions-ia'],
    queryFn: async () =>
      (
        await api.get<DecisionIA[]>('/api/validation/decisions-ia/', {
          params: { limite: 200 },
        })
      ).data,
  })
  return (
    <Main fluid className='space-y-3'>
      {requete.isPending ? (
        <Chargement lignes={6} />
      ) : requete.isError ? (
        <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
      ) : requete.data.length === 0 ? (
        <Vide icone={Bot} titre='Aucune décision enregistrée'>
          Le journal du moteur adaptatif est vide (ou le service IA est arrêté).
        </Vide>
      ) : (
        <>
          <p className='text-sm text-muted-foreground'>
            Journal des sélections et arrêts décidés par le moteur IA, du plus
            récent au plus ancien.
          </p>
          <div className='rounded-md border'>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Date</TableHead>
                  <TableHead>Session</TableHead>
                  <TableHead>Politique</TableHead>
                  <TableHead>Question choisie</TableHead>
                  <TableHead className='text-end'>θ</TableHead>
                  <TableHead className='text-end'>Erreur type</TableHead>
                  <TableHead className='text-end'>Confiance</TableHead>
                  <TableHead className='text-end'>Candidats</TableHead>
                  <TableHead>Détails</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {requete.data.map((d) => (
                  <TableRow key={d.id} className='align-top'>
                    <TableCell className='text-xs whitespace-nowrap text-muted-foreground tabular-nums'>
                      {dateCourte(d.date)}
                    </TableCell>
                    <TableCell className='font-mono text-xs'>
                      {d.session_ref}
                    </TableCell>
                    <TableCell className='text-xs'>{d.politique}</TableCell>
                    <TableCell>
                      {d.cle ? (
                        <LienQuestion cle={d.cle} />
                      ) : (
                        <Badge variant='secondary'>Arrêt</Badge>
                      )}
                    </TableCell>
                    <TableCell className='text-end text-xs tabular-nums'>
                      {nombre(d.theta)}
                    </TableCell>
                    <TableCell className='text-end text-xs tabular-nums'>
                      {nombre(d.se)}
                    </TableCell>
                    <TableCell className='text-end text-xs tabular-nums'>
                      {pourcent(d.confiance != null ? d.confiance * 100 : null)}
                    </TableCell>
                    <TableCell className='text-end text-xs tabular-nums'>
                      {d.nb_candidats ?? '—'}
                    </TableCell>
                    <TableCell className='max-w-72 whitespace-normal'>
                      <Valeur v={d.details} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </>
      )}
    </Main>
  )
}
