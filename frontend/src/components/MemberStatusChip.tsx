import Chip from '@mui/material/Chip'
import type { ChipProps } from '@mui/material/Chip'
import type { MemberStatus } from '../api/types'
import { messages } from '../messages'

const statusProps: Record<MemberStatus, Pick<ChipProps, 'color' | 'variant'>> = {
  active: { color: 'success', variant: 'outlined' },
  inactive: { color: 'warning', variant: 'outlined' },
}

// The status a participant chose for themself in the project.
export function MemberStatusChip({ status }: { status: MemberStatus }) {
  return (
    <Chip
      size="small"
      label={messages.members.statuses[status]}
      {...statusProps[status]}
    />
  )
}
