import { useEffect, useState } from 'react'
import { Link } from '@tanstack/react-router'
import { ArrowRight, CheckCircle2, ClipboardCheck, Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { messageErreur, statutHttp } from '@/lib/api'
import { LETTRES, LIBELLE_MATIERE } from '@/lib/libelles'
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
import { useChapitres } from '@/features/quiz/api'
import {
  LIBELLE_VERIFICATION,
  duree,
  useReponseAveugle,
  useSuivantAudit,
  useVerdictAudit,
  type ElementAudit,
  type ProgressionAudit,
  type Revelation,
  type Verdict,
  type VerdictAudit,
} from './audit-api'
import { PageSource } from './detail'

/** Keyboard shortcuts stay off while typing in a field. */
function dansUnChamp(e: KeyboardEvent) {
  const cible = e.target as HTMLElement | null
  return !!cible?.closest(
    'input, textarea, select, [contenteditable="true"], [role="dialog"], [role="listbox"]'
  )
}

/** Enter on a real button activates it; on a radio choice it confirms the step. */
function surUnBouton(e: KeyboardEvent) {
  const bouton = (e.target as HTMLElement | null)?.closest('button')
  return !!bouton && bouton.getAttribute('role') !== 'radio'
}

export function Audit() {
  const requete = useSuivantAudit()

  if (requete.isPending)
    return (
      <Main fluid>
        <Chargement lignes={8} />
      </Main>
    )
  if (requete.isError)
    return (
      <Main fluid>
        {statutHttp(requete.error) === 404 ? (
          <Vide icone={ClipboardCheck} titre='Aucune campagne d’audit'>
            Créer une campagne avec{' '}
            <code className='font-mono text-xs'>
              manage.py creer_audit --n 150 --graine 30 --double 40
            </code>
            .
          </Vide>
        ) : (
          <Erreur erreur={requete.error} reessayer={() => requete.refetch()} />
        )}
      </Main>
    )

  const { element, progression } = requete.data
  return (
    <Main fluid className='space-y-4'>
      <Progression p={progression} />
      {element ? (
        <Element key={element.id} element={element} />
      ) : (
        <Vide
          icone={CheckCircle2}
          titre='Plus rien à relire pour toi'
          action={
            <Button asChild variant='outline'>
              <Link to='/validation/audit/resultats'>Voir les résultats</Link>
            </Button>
          }
        >
          {progression.revues_terminees} / {progression.revues_attendues}{' '}
          relectures faites dans la campagne.
        </Vide>
      )}
    </Main>
  )
}

function Progression({ p }: { p: ProgressionAudit }) {
  const part = p.revues_attendues
    ? (p.revues_terminees / p.revues_attendues) * 100
    : 0
  return (
    <div className='space-y-2'>
      <div className='flex flex-wrap items-center gap-x-4 gap-y-1 text-sm tabular-nums'>
        <span className='font-medium'>{p.audit.nom}</span>
        <span className='text-muted-foreground'>
          Campagne {p.revues_terminees} / {p.revues_attendues}
        </span>
        <span className='text-muted-foreground'>
          Moi {p.mes_revues} · reste {p.restant_pour_moi}
        </span>
        <span className='text-muted-foreground'>
          Temps {duree(p.mon_temps_secondes)}
        </span>
        <Link
          to='/validation/audit/resultats'
          className='ms-auto rounded px-1 py-2 text-muted-foreground underline-offset-4 hover:text-foreground hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none'
        >
          Résultats
        </Link>
      </div>
      <div
        className='h-1 overflow-hidden rounded-full bg-muted'
        role='progressbar'
        aria-label='Avancement de la campagne'
        aria-valuemin={0}
        aria-valuemax={p.revues_attendues}
        aria-valuenow={p.revues_terminees}
      >
        <div className='h-full bg-primary' style={{ width: `${part}%` }} />
      </div>
    </div>
  )
}

function Element({ element: e }: { element: ElementAudit }) {
  // Time spent on this item, from first display to the verdict.
  const [debut] = useState(() => Date.now())

  return (
    <div className='grid grid-cols-1 gap-6 @4xl/content:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]'>
      <div className='space-y-4 @4xl/content:sticky @4xl/content:top-20 @4xl/content:max-h-[calc(100svh-6rem)] @4xl/content:overflow-y-auto @4xl/content:pe-1'>
        <PageSource question={e} />
      </div>
      <div className='space-y-5'>
        <div className='flex flex-wrap items-center gap-2 text-xs text-muted-foreground'>
          <span className='font-mono text-sm text-foreground'>{e.cle}</span>
          <span className='tabular-nums'>#{e.ordre}</span>
          <span>
            {e.concours} {e.annee ?? ''} {e.filiere}
          </span>
          <span>{LIBELLE_MATIERE[e.matiere] ?? e.matiere}</span>
          {e.double && <Badge variant='outline'>Double relecture</Badge>}
        </div>
        {e.contexte && (
          <div className='rounded-md border bg-muted/30 p-3 text-sm'>
            <MathText texte={e.contexte} />
          </div>
        )}
        <div className='text-base'>
          <MathText texte={e.enonce} />
          {e.unite && e.type === 'reponse_courte' && (
            <span className='ms-2 text-sm text-muted-foreground'>
              (unité : {e.unite})
            </span>
          )}
        </div>
        {e.etape === 'aveugle' || !e.revelation ? (
          <EtapeAveugle element={e} />
        ) : (
          <EtapeVerdict element={e} revelation={e.revelation} debut={debut} />
        )}
      </div>
    </div>
  )
}

/* ---------------- Step 1: the reviewer answers before seeing anything ---------------- */

function EtapeAveugle({ element: e }: { element: ElementAudit }) {
  const [option, setOption] = useState<number | null>(null)
  const [texte, setTexte] = useState('')
  const [neSaitPas, setNeSaitPas] = useState(false)
  const envoi = useReponseAveugle(e.id)
  const qcm = e.type === 'qcm'
  const pret = neSaitPas || (qcm ? option != null : texte.trim() !== '')

  const envoyer = () => {
    if (!pret || envoi.isPending) return
    envoi.mutate(
      neSaitPas
        ? { ne_sait_pas: true }
        : qcm
          ? { reponse_option: option }
          : { reponse_texte: texte.trim() },
      {
        onError: (err) =>
          toast.error(messageErreur(err, 'Réponse non enregistrée.')),
      }
    )
  }

  // 1–6: pick an option; 0: « je ne sais pas »; Enter: confirm.
  useEffect(() => {
    const surTouche = (ev: KeyboardEvent) => {
      if (ev.ctrlKey || ev.metaKey || ev.altKey || dansUnChamp(ev)) return
      const chiffre = Number(ev.key)
      if (qcm && /^[1-6]$/.test(ev.key) && chiffre <= e.options.length) {
        ev.preventDefault()
        setOption(chiffre - 1)
        setNeSaitPas(false)
      } else if (ev.key === '0') {
        ev.preventDefault()
        setNeSaitPas(true)
        setOption(null)
      } else if (ev.key === 'Enter' && !surUnBouton(ev)) {
        ev.preventDefault()
        envoyer()
      }
    }
    document.addEventListener('keydown', surTouche)
    return () => document.removeEventListener('keydown', surTouche)
  })

  return (
    <form
      className='space-y-4'
      onSubmit={(ev) => {
        ev.preventDefault()
        envoyer()
      }}
    >
      <h2 className='text-sm font-medium'>1. Ta réponse</h2>
      {qcm ? (
        <div role='radiogroup' aria-label='Ta réponse' className='space-y-2'>
          {e.options.map((o, i) => (
            <button
              key={i}
              type='button'
              role='radio'
              aria-checked={option === i}
              onClick={() => {
                setOption(i)
                setNeSaitPas(false)
              }}
              className={cn(
                'flex min-h-10 w-full items-start gap-3 rounded-md border p-2 text-start text-sm transition-colors hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none',
                option === i && 'border-primary bg-primary/5'
              )}
            >
              <kbd className='mt-0.5 shrink-0 rounded border px-1.5 text-xs text-muted-foreground tabular-nums'>
                {i + 1}
              </kbd>
              <span className='font-semibold'>{LETTRES[i]}</span>
              <span className='min-w-0 flex-1'>
                <MathText texte={o} />
              </span>
            </button>
          ))}
        </div>
      ) : (
        <div className='space-y-2'>
          <Label htmlFor='reponse-aveugle' className='sr-only'>
            Ta réponse
          </Label>
          <Input
            id='reponse-aveugle'
            autoFocus
            value={texte}
            disabled={neSaitPas}
            onChange={(ev) => setTexte(ev.target.value)}
            placeholder={e.unite ? `Valeur en ${e.unite}` : 'Ta réponse'}
            className='font-mono'
            autoComplete='off'
          />
          {texte.trim() && (
            <div className='text-sm text-muted-foreground'>
              <MathText texte={`$${texte}$`} />
            </div>
          )}
        </div>
      )}
      <div className='flex flex-wrap items-center gap-2'>
        <Button
          type='button'
          variant={neSaitPas ? 'secondary' : 'outline'}
          aria-pressed={neSaitPas}
          onClick={() => {
            setNeSaitPas((v) => !v)
            setOption(null)
          }}
        >
          Je ne sais pas
          <kbd className='rounded border px-1 text-[10px] text-muted-foreground'>
            0
          </kbd>
        </Button>
        <Button
          type='submit'
          disabled={!pret || envoi.isPending}
          className='ms-auto'
        >
          {envoi.isPending && <Loader2 className='animate-spin' aria-hidden />}
          Voir la réponse stockée
          <kbd className='rounded border px-1 text-[10px] opacity-70'>↵</kbd>
        </Button>
      </div>
    </form>
  )
}

/* ---------------- Step 2: reveal, verdicts, optional corrections ---------------- */

function Choix<T extends string>({
  libelle,
  valeur,
  onChange,
  options,
}: {
  libelle: string
  valeur: T | ''
  onChange: (v: T) => void
  options: { valeur: T; libelle: string }[]
}) {
  const ton: Record<string, string> = {
    oui: 'border-emerald-600/60 bg-emerald-600/10 text-emerald-800 dark:text-emerald-300',
    non: 'border-red-600/60 bg-red-600/10 text-red-800 dark:text-red-300',
    incertain:
      'border-amber-500/60 bg-amber-500/10 text-amber-800 dark:text-amber-300',
  }
  return (
    <div className='flex flex-wrap items-center gap-2'>
      <span className='min-w-48 flex-1 text-sm'>{libelle}</span>
      <div role='radiogroup' aria-label={libelle} className='flex gap-1'>
        {options.map((o) => (
          <button
            key={o.valeur}
            type='button'
            role='radio'
            aria-checked={valeur === o.valeur}
            onClick={() => onChange(o.valeur)}
            className={cn(
              'h-10 min-w-16 rounded-md border px-3 text-sm transition-colors hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none',
              valeur === o.valeur && ton[o.valeur]
            )}
          >
            {o.libelle}
          </button>
        ))}
      </div>
    </div>
  )
}

const OUI_NON = [
  { valeur: 'oui' as const, libelle: 'Oui' },
  { valeur: 'non' as const, libelle: 'Non' },
]

function EtapeVerdict({
  element: e,
  revelation: r,
  debut,
}: {
  element: ElementAudit
  revelation: Revelation
  debut: number
}) {
  const qcm = e.type === 'qcm'
  const moi = r.ma_reponse
  const [enonce, setEnonce] = useState<'oui' | 'non' | ''>('')
  const [reponse, setReponse] = useState<Verdict | ''>('')
  const [chapitre, setChapitre] = useState<'oui' | 'non' | ''>('')
  const [concorde, setConcorde] = useState<'oui' | 'non' | ''>('')
  const [chapitreCorrige, setChapitreCorrige] = useState('')
  const [enonceCorrige, setEnonceCorrige] = useState(e.enonce)
  const [bonneCorrigee, setBonneCorrigee] = useState<number | null>(
    r.bonne_reponse
  )
  const [reponseCorrigee, setReponseCorrigee] = useState(r.reponse)
  const [numeriqueCorrige, setNumeriqueCorrige] = useState(
    r.reponse_numerique != null ? String(r.reponse_numerique) : ''
  )
  const [commentaire, setCommentaire] = useState('')
  const chapitres = useChapitres(undefined)
  const verdict = useVerdictAudit(e.id)

  const concordeRequise = !moi.ne_sait_pas && r.concorde_auto === null
  const complet =
    !!enonce &&
    !!reponse &&
    !!chapitre &&
    (chapitre === 'oui' || !!chapitreCorrige) &&
    (!concordeRequise || !!concorde)

  const envoyer = () => {
    if (!complet || verdict.isPending || verdict.isSuccess) return
    const corrections: Record<string, unknown> = {}
    if (enonce === 'non' && enonceCorrige.trim() && enonceCorrige !== e.enonce)
      corrections.enonce = enonceCorrige
    if (reponse === 'non') {
      if (qcm && bonneCorrigee != null && bonneCorrigee !== r.bonne_reponse)
        corrections.bonne_reponse = bonneCorrigee
      if (!qcm && reponseCorrigee.trim() && reponseCorrigee !== r.reponse)
        corrections.reponse = reponseCorrigee
      const n = numeriqueCorrige.trim().replace(',', '.')
      if (
        !qcm &&
        n &&
        Number(n) !== r.reponse_numerique &&
        !Number.isNaN(Number(n))
      )
        corrections.reponse_numerique = Number(n)
    }
    const donnees: VerdictAudit = {
      enonce_fidele: enonce as 'oui' | 'non',
      reponse_correcte: reponse as Verdict,
      chapitre_correct: chapitre as 'oui' | 'non',
      chapitre_corrige: chapitre === 'non' ? chapitreCorrige : '',
      concorde: concordeRequise ? concorde === 'oui' : null,
      corrections,
      commentaire,
      duree_secondes: Math.round((Date.now() - debut) / 1000),
    }
    verdict.mutate(donnees, {
      onError: (err) =>
        toast.error(messageErreur(err, 'Verdict non enregistré.')),
    })
  }

  // Enter: next item once every verdict is given.
  useEffect(() => {
    const surTouche = (ev: KeyboardEvent) => {
      if (ev.ctrlKey || ev.metaKey || ev.altKey || dansUnChamp(ev)) return
      if (ev.key === 'Enter' && !surUnBouton(ev)) {
        ev.preventDefault()
        envoyer()
      }
    }
    document.addEventListener('keydown', surTouche)
    return () => document.removeEventListener('keydown', surTouche)
  })

  const maReponse = moi.ne_sait_pas
    ? 'Je ne sais pas'
    : qcm && moi.option != null
      ? `${LETTRES[moi.option]}`
      : moi.texte

  return (
    <form
      className='space-y-5'
      onSubmit={(ev) => {
        ev.preventDefault()
        envoyer()
      }}
    >
      <section className='space-y-3 rounded-md border p-3 text-sm'>
        <div className='flex flex-wrap items-center gap-x-6 gap-y-1'>
          <span>
            <span className='text-muted-foreground'>Ta réponse : </span>
            {qcm || moi.ne_sait_pas ? (
              maReponse
            ) : (
              <MathText texte={`$${moi.texte}$`} />
            )}
          </span>
          {r.concorde_auto !== null && (
            <Badge
              variant='outline'
              className={
                r.concorde_auto
                  ? 'border-emerald-600/50 text-emerald-700 dark:text-emerald-400'
                  : 'border-red-600/50 text-red-700 dark:text-red-400'
              }
            >
              {r.concorde_auto ? 'Même réponse' : 'Réponse différente'}
            </Badge>
          )}
        </div>
        {qcm ? (
          <ul className='space-y-1'>
            {e.options.map((o, i) => (
              <li
                key={i}
                className={cn(
                  'flex items-start gap-2 rounded px-2 py-1',
                  r.bonne_reponse === i && 'bg-emerald-600/10'
                )}
              >
                <span className='w-4 font-semibold'>{LETTRES[i]}</span>
                <span className='min-w-0 flex-1'>
                  <MathText texte={o} />
                </span>
                {r.bonne_reponse === i && (
                  <span className='text-xs text-emerald-700 dark:text-emerald-400'>
                    stockée
                  </span>
                )}
                {moi.option === i && (
                  <span className='text-xs text-muted-foreground'>toi</span>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <div>
            <span className='text-muted-foreground'>Réponse stockée : </span>
            <MathText texte={r.reponse || '—'} />
            {r.reponse_numerique != null && (
              <span className='ms-2 text-muted-foreground tabular-nums'>
                ≈ {r.reponse_numerique} {e.unite}
              </span>
            )}
          </div>
        )}
        {concordeRequise && (
          <Choix
            libelle='Ta réponse est-elle la même ?'
            valeur={concorde}
            onChange={setConcorde}
            options={OUI_NON}
          />
        )}
        <div className='text-xs text-muted-foreground'>
          Chapitre {r.chapitre} · {r.chapitre_nom} ·{' '}
          {LIBELLE_VERIFICATION[r.verification_solution]}
        </div>
        {r.explication && (
          <div className='border-t pt-2'>
            <h3 className='mb-1 text-xs font-medium text-muted-foreground'>
              Explication
            </h3>
            <div className='whitespace-pre-line'>
              <MathText texte={r.explication} />
            </div>
          </div>
        )}
        {r.solution && (
          <details className='border-t pt-2'>
            <summary className='cursor-pointer text-xs font-medium text-muted-foreground'>
              Correction rédigée
              {r.solution_reponse ? ' · ' : ''}
              {r.solution_reponse && <MathText texte={r.solution_reponse} />}
            </summary>
            <div className='mt-2 whitespace-pre-line'>
              <MathText texte={r.solution} />
            </div>
          </details>
        )}
      </section>

      <section className='space-y-3'>
        <h2 className='text-sm font-medium'>2. Verdicts</h2>
        <Choix
          libelle='Énoncé fidèle au scan'
          valeur={enonce}
          onChange={setEnonce}
          options={OUI_NON}
        />
        {enonce === 'non' && (
          <Textarea
            aria-label='Énoncé corrigé'
            value={enonceCorrige}
            onChange={(ev) => setEnonceCorrige(ev.target.value)}
            rows={4}
            className='font-mono text-sm'
          />
        )}
        <Choix
          libelle='Réponse stockée correcte'
          valeur={reponse}
          onChange={setReponse}
          options={[...OUI_NON, { valeur: 'incertain', libelle: 'Incertain' }]}
        />
        {reponse === 'non' &&
          (qcm ? (
            <FiltreSelect
              label='Bonne réponse'
              valeur={bonneCorrigee != null ? String(bonneCorrigee) : ''}
              onChange={(v) => setBonneCorrigee(v === '' ? null : Number(v))}
              options={e.options.map((_, i) => ({
                valeur: String(i),
                libelle: LETTRES[i],
              }))}
              tous={null}
              className='max-w-48'
            />
          ) : (
            <div className='grid grid-cols-1 gap-3 sm:grid-cols-[2fr_1fr]'>
              <div className='space-y-1'>
                <Label
                  htmlFor='reponse-corrigee'
                  className='text-xs text-muted-foreground'
                >
                  Réponse attendue (LaTeX)
                </Label>
                <Input
                  id='reponse-corrigee'
                  value={reponseCorrigee}
                  onChange={(ev) => setReponseCorrigee(ev.target.value)}
                  className='font-mono'
                />
              </div>
              <div className='space-y-1'>
                <Label
                  htmlFor='numerique-corrige'
                  className='text-xs text-muted-foreground'
                >
                  Valeur numérique
                </Label>
                <Input
                  id='numerique-corrige'
                  value={numeriqueCorrige}
                  onChange={(ev) => setNumeriqueCorrige(ev.target.value)}
                  inputMode='decimal'
                  className='font-mono tabular-nums'
                />
              </div>
            </div>
          ))}
        <Choix
          libelle='Chapitre correct'
          valeur={chapitre}
          onChange={setChapitre}
          options={OUI_NON}
        />
        {chapitre === 'non' && (
          <FiltreSelect
            label='Chapitre corrigé'
            valeur={chapitreCorrige}
            onChange={setChapitreCorrige}
            options={(chapitres.data ?? [])
              .filter((c) => c.code !== r.chapitre)
              .map((c) => ({
                valeur: c.code,
                libelle: `${c.code} · ${c.nom}`,
              }))}
            tous={null}
          />
        )}
        <Textarea
          aria-label='Commentaire'
          placeholder='Commentaire (facultatif)'
          value={commentaire}
          onChange={(ev) => setCommentaire(ev.target.value)}
          rows={2}
          className='text-sm'
        />
      </section>

      <div className='flex flex-wrap items-center gap-3'>
        <Link
          to='/validation/$cle'
          params={{ cle: e.cle }}
          search={{ statut: 'tous' }}
          className='rounded px-1 py-2 text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none'
        >
          Autre correction dans la file
        </Link>
        <Button
          type='submit'
          disabled={!complet || verdict.isPending || verdict.isSuccess}
          className='ms-auto'
        >
          {(verdict.isPending || verdict.isSuccess) && (
            <Loader2 className='animate-spin' aria-hidden />
          )}
          Suivant
          <kbd className='rounded border px-1 text-[10px] opacity-70'>↵</kbd>
          <ArrowRight aria-hidden />
        </Button>
      </div>
    </form>
  )
}
