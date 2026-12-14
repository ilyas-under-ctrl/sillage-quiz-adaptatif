import { ChevronsUpDown, LogOut } from 'lucide-react'
import useDialogState from '@/hooks/use-dialog-state'
import { useMoi } from '@/hooks/use-moi'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from '@/components/ui/sidebar'
import { SignOutDialog } from '@/components/sign-out-dialog'

const ROLES: Record<string, string> = {
  candidat: 'Candidat',
  validateur: 'Validateur',
  admin: 'Administrateur',
}

export function NavUser() {
  const { isMobile } = useSidebar()
  const [open, setOpen] = useDialogState()
  const { data: moi } = useMoi()

  const nom = moi?.first_name || moi?.username || '…'
  const initiales = (moi?.first_name || moi?.username || '?')
    .slice(0, 2)
    .toUpperCase()
  const detail = moi
    ? [ROLES[moi.role] ?? moi.role, moi.concours_vises.join(' · ')]
        .filter(Boolean)
        .join(' — ')
    : ''

  return (
    <>
      <SidebarMenu>
        <SidebarMenuItem>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <SidebarMenuButton
                size='lg'
                className='data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground'
                aria-label='Menu du compte'
              >
                <Avatar className='h-8 w-8 rounded-md'>
                  <AvatarFallback className='rounded-md text-xs'>
                    {initiales}
                  </AvatarFallback>
                </Avatar>
                <div className='grid flex-1 text-start text-sm leading-tight'>
                  <span className='truncate font-semibold'>{nom}</span>
                  <span className='truncate text-xs text-muted-foreground'>
                    {detail}
                  </span>
                </div>
                <ChevronsUpDown className='ms-auto size-4' />
              </SidebarMenuButton>
            </DropdownMenuTrigger>
            <DropdownMenuContent
              className='w-(--radix-dropdown-menu-trigger-width) min-w-56 rounded-lg'
              side={isMobile ? 'bottom' : 'right'}
              align='end'
              sideOffset={4}
            >
              <DropdownMenuLabel className='font-normal'>
                <div className='grid text-sm leading-tight'>
                  <span className='truncate font-semibold'>
                    {moi?.username}
                  </span>
                  {moi?.email && (
                    <span className='truncate text-xs text-muted-foreground'>
                      {moi.email}
                    </span>
                  )}
                  {moi?.filiere && (
                    <span className='truncate text-xs text-muted-foreground'>
                      Filière {moi.filiere}
                    </span>
                  )}
                </div>
              </DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                variant='destructive'
                onClick={() => setOpen(true)}
              >
                <LogOut />
                Se déconnecter
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </SidebarMenuItem>
      </SidebarMenu>

      <SignOutDialog open={!!open} onOpenChange={setOpen} />
    </>
  )
}
