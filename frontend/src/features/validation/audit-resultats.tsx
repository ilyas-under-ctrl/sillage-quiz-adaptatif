import { Link } from '@tanstack/react-router'
import { ArrowLeft, ClipboardCheck } from 'lucide-react'
import { statutHttp } from '@/lib/api'
import { LIBELLE_MATIERE } from '@/lib/libelles'
import { Button } from '@/components/ui/button'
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
import {
  LIBELLE_ASPECT,
  LIBELLE_VERIFICATION,
  duree,
  tauxIc,
  useResultatsAudit,
  type Aspect,
  type ResultatsAudit,
} from './audit-api'

const ASPECTS: Aspect[] = ['enonce', 'reponse', 'chapitre']

function nombre(v: number | null | undefined, decimales = 2) {
  return v == null ? '—' : v.toFixed(decimales).replace('.', ',')
}

function libelleStrate(strate: string) {
  const [matiere, verification] = strate.split('/')
  return `${LIBELLE_MATIERE[matiere] ?? matiere} · ${LIBELLE_VERIFICATION[verification] ?? verification}`
}

export function ResultatsAuditPage() {
  const requete = useResultatsAudit()
  return (
    <Main fluid className='space-y-6'>
      <Button asChild variant='ghost' className='px-2'>
        <Link to='/validation/audit'>
          <ArrowLeft aria-hidden />
          Audit
        </Link>
      </Button>
      {requete.isPending ? (
        <Chargement lignes={6} />
      ) : requete.isError ? (
        statutHttp(requete.error) === 404 ? (
          <Vide icone={ClipboardCheck} titre='Aucune campagne d’audit' />
        ) : (
          <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
        )
      ) : (
        <Resultats r={requete.data} />
      )}
    </Main>
  )
}

function Resultats({ r }: { r: ResultatsAudit }) {
  const strates = Object.keys(r.aspects.enonce.par_strate)
  const matieres = Object.keys(r.aspects.enonce.par_matiere)
  return (
    <>
      <dl className='grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-5'>
        <Fait
          libelle='Campagne'
          valeur={`${r.audit.nom} (graine ${r.audit.graine})`}
        />
        <Fait
          libelle='Questions relues'
          valeur={`${r.elements_relus} / ${r.elements}`}
        />
        <Fait libelle='Relectures' valeur={String(r.revues_terminees)} />
        <Fait libelle='Doubles complètes' valeur={String(r.doubles_complets)} />
        <Fait
          libelle='Durée médiane'
          valeur={duree(r.duree_mediane_secondes)}
        />
      </dl>

      <section className='space-y-2'>
        <h2 className='text-sm font-medium'>
          Taux d’erreur (IC de Wilson à 95 %)
        </h2>
        <div className='rounded-md border'>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Aspect</TableHead>
                <TableHead className='text-end'>Jugées</TableHead>
                <TableHead className='text-end'>Erreurs</TableHead>
                <TableHead className='text-end'>Incertaines</TableHead>
                <TableHead className='text-end'>Échantillon</TableHead>
                <TableHead className='text-end'>Banque (repondéré)</TableHead>
                <TableHead className='text-end'>n efficace</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {ASPECTS.map((a) => {
                const x = r.aspects[a]
                return (
                  <TableRow key={a} className='tabular-nums'>
                    <TableCell>{LIBELLE_ASPECT[a]}</TableCell>
                    <TableCell className='text-end'>{x.brut.n}</TableCell>
                    <TableCell className='text-end'>{x.brut.erreurs}</TableCell>
                    <TableCell className='text-end'>{x.incertains}</TableCell>
                    <TableCell className='text-end'>
                      {tauxIc(x.brut.taux, x.brut.ic95)}
                    </TableCell>
                    <TableCell className='text-end font-medium'>
                      {tauxIc(x.pondere.taux, x.pondere.ic95)}
                      <Couverture valeur={x.pondere.couverture} />
                    </TableCell>
                    <TableCell className='text-end'>
                      {nombre(x.pondere.n_efficace, 1)}
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </div>
        <p className='text-xs text-muted-foreground'>
          0 erreur sur n questions : borne haute ≈ 3,7 / n (n = 150 : 2,5 %).
        </p>
      </section>

      <section className='space-y-2'>
        <h2 className='text-sm font-medium'>Par matière (repondéré)</h2>
        <div className='rounded-md border'>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Matière</TableHead>
                {ASPECTS.map((a) => (
                  <TableHead key={a} className='text-end'>
                    {LIBELLE_ASPECT[a]}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {matieres.map((m) => (
                <TableRow key={m} className='tabular-nums'>
                  <TableCell>{LIBELLE_MATIERE[m] ?? m}</TableCell>
                  {ASPECTS.map((a) => {
                    const x = r.aspects[a].par_matiere[m]
                    return (
                      <TableCell key={a} className='text-end'>
                        {tauxIc(x.pondere.taux, x.pondere.ic95)}
                        <Couverture valeur={x.pondere.couverture} />
                        <span className='ms-1 text-xs text-muted-foreground'>
                          {x.erreurs}/{x.n}
                        </span>
                      </TableCell>
                    )
                  })}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </section>

      <section className='space-y-2'>
        <h2 className='text-sm font-medium'>Par strate</h2>
        <div className='rounded-md border'>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Strate</TableHead>
                <TableHead className='text-end'>Banque</TableHead>
                {ASPECTS.map((a) => (
                  <TableHead key={a} className='text-end'>
                    {LIBELLE_ASPECT[a]}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {strates.map((s) => (
                <TableRow key={s} className='tabular-nums'>
                  <TableCell>{libelleStrate(s)}</TableCell>
                  <TableCell className='text-end'>
                    {r.aspects.enonce.par_strate[s].population}
                  </TableCell>
                  {ASPECTS.map((a) => {
                    const x = r.aspects[a].par_strate[s]
                    return (
                      <TableCell key={a} className='text-end'>
                        {tauxIc(x.taux, x.ic95)}
                        <span className='ms-1 text-xs text-muted-foreground'>
                          {x.erreurs}/{x.n}
                        </span>
                      </TableCell>
                    )
                  })}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </section>

      <div className='grid grid-cols-1 gap-6 @4xl/content:grid-cols-2'>
        <section className='space-y-2'>
          <h2 className='text-sm font-medium'>
            Accord entre les deux validateurs
          </h2>
          <div className='rounded-md border'>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Aspect</TableHead>
                  <TableHead className='text-end'>Questions</TableHead>
                  <TableHead className='text-end'>Accord</TableHead>
                  <TableHead className='text-end'>Kappa</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {ASPECTS.map((a) => {
                  const x = r.accord_inter_juges[a]
                  return (
                    <TableRow key={a} className='tabular-nums'>
                      <TableCell>{LIBELLE_ASPECT[a]}</TableCell>
                      <TableCell className='text-end'>{x.n}</TableCell>
                      <TableCell className='text-end'>
                        {tauxIc(x.accord, null)}
                      </TableCell>
                      <TableCell className='text-end'>
                        {nombre(x.kappa)}
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          </div>
        </section>

        <section className='space-y-2'>
          <h2 className='text-sm font-medium'>
            Réponse à l’aveugle = réponse stockée
          </h2>
          <div className='rounded-md border'>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Type</TableHead>
                  <TableHead className='text-end'>Réponses</TableHead>
                  <TableHead className='text-end'>Concordance</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <TableRow className='tabular-nums'>
                  <TableCell>Toutes</TableCell>
                  <TableCell className='text-end'>
                    {r.reponse_aveugle.n}
                  </TableCell>
                  <TableCell className='text-end'>
                    {tauxIc(r.reponse_aveugle.taux, r.reponse_aveugle.ic95)}
                  </TableCell>
                </TableRow>
                {(['qcm', 'reponse_courte'] as const).map((t) => {
                  const x = r.reponse_aveugle.par_type[t]
                  return (
                    <TableRow key={t} className='tabular-nums'>
                      <TableCell>
                        {t === 'qcm' ? 'QCM' : 'Réponse courte'}
                      </TableCell>
                      <TableCell className='text-end'>{x.n}</TableCell>
                      <TableCell className='text-end'>
                        {tauxIc(x.taux, x.ic95)}
                      </TableCell>
                    </TableRow>
                  )
                })}
                <TableRow className='tabular-nums'>
                  <TableCell>Je ne sais pas</TableCell>
                  <TableCell className='text-end'>
                    {r.reponse_aveugle.ne_sait_pas}
                  </TableCell>
                  <TableCell className='text-end'>—</TableCell>
                </TableRow>
              </TableBody>
            </Table>
          </div>
        </section>
      </div>
    </>
  )
}

function Fait({ libelle, valeur }: { libelle: string; valeur: string }) {
  return (
    <div className='min-w-0'>
      <dt className='text-xs text-muted-foreground'>{libelle}</dt>
      <dd className='truncate tabular-nums' title={valeur}>
        {valeur}
      </dd>
    </div>
  )
}

/** Share of the bank whose strata have at least one judged question (shown below 100 %). */
function Couverture({ valeur }: { valeur: number }) {
  if (valeur >= 1) return null
  return (
    <span
      className='ms-1 text-xs text-amber-700 dark:text-amber-400'
      title='Part de la banque représentée : des strates n’ont encore aucune question jugée'
    >
      couverture {Math.round(valeur * 100)} %
    </span>
  )
}
