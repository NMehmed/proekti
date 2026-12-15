import Chip from '@mui/material/Chip'
import type { ChipProps } from '@mui/material/Chip'
import type { Role } from '../api/types'
import { messages } from '../messages'

const roleProps: Record<Role, Pick<ChipProps, 'color' | 'variant'>> = {
  owner: { color: 'primary' },
  admin: { color: 'secondary' },
  member: { color: 'default', variant: 'outlined' },
  viewer: { color: 'default', variant: 'outlined' },
}

export function RoleChip({ role }: { role: Role }) {
  return <Chip size="small" label={messages.roles[role]} {...roleProps[role]} />
}
