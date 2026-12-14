import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Flag, Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { api, messageErreur } from '@/lib/api'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'

/** "Signaler une erreur" button + dialog (POST /api/questions/{cle}/signaler/). */
export function SignalerDialog({ cle }: { cle: string }) {
  const [ouvert, setOuvert] = useState(false)
  const [message, setMessage] = useState('')
  const envoi = useMutation({
    mutationFn: () =>
      api.post(`/api/questions/${encodeURIComponent(cle)}/signaler/`, {
        message: message.trim(),
      }),
    onSuccess: () => {
      toast.success('Merci, ton signalement a été transmis aux validateurs.')
      setMessage('')
      setOuvert(false)
    },
  })

  return (
    <Dialog
      open={ouvert}
      onOpenChange={(o) => {
        setOuvert(o)
        if (!o) envoi.reset()
      }}
    >
      <DialogTrigger asChild>
        <Button variant='ghost' className='text-muted-foreground'>
          <Flag aria-hidden />
          Signaler une erreur
        </Button>
      </DialogTrigger>
      <DialogContent className='sm:max-w-md'>
        <DialogHeader>
          <DialogTitle>Signaler une erreur</DialogTitle>
          <DialogDescription>
            Énoncé illisible, mauvaise réponse, figure manquante… Décris ce qui
            ne va pas.
          </DialogDescription>
        </DialogHeader>
        <form
          className='space-y-3'
          onSubmit={(e) => {
            e.preventDefault()
            if (message.trim()) envoi.mutate()
          }}
        >
          <div className='space-y-1.5'>
            <Label htmlFor={`signaler-${cle}`}>Description</Label>
            <Textarea
              id={`signaler-${cle}`}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              maxLength={2000}
              rows={4}
              required
            />
          </div>
          {envoi.isError && (
            <p role='alert' className='text-sm text-destructive'>
              {messageErreur(envoi.error)}
            </p>
          )}
          <DialogFooter>
            <Button
              type='button'
              variant='outline'
              onClick={() => setOuvert(false)}
            >
              Annuler
            </Button>
            <Button disabled={!message.trim() || envoi.isPending}>
              {envoi.isPending && <Loader2 className='animate-spin' />}
              Envoyer
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
