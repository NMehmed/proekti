import { Button, Card, CardContent, CardHeader, Typography } from '@mui/material'
import Edit from '@mui/icons-material/Edit'
import type { ProjectWithRole } from '../api/types'
import { formatMoney } from '../format'
import { fill, messages } from '../messages'

interface BudgetCardProps {
  project: ProjectWithRole
  // Whether this user is the project's own lead, who says what is foreseen.
  canManage: boolean
  onChange: () => void
}

// What the lead foresees to spend on the project, for everybody who sees it.
export function BudgetCard({ project, canManage, onChange }: BudgetCardProps) {
  const budget = project.planned_budget
  return (
    <Card>
      <CardHeader
        title={messages.budget.title}
        // The actions drop under the title when the card is too narrow for both.
        sx={{ flexWrap: 'wrap', rowGap: 1, '& .MuiCardHeader-action': { m: 0 } }}
        action={
          canManage && (
            <Button startIcon={<Edit />} onClick={onChange}>
              {budget === null ? messages.budget.set : messages.budget.change}
            </Button>
          )
        }
      />
      <CardContent>
        <Typography sx={{ color: budget === null ? 'text.secondary' : undefined }}>
          {budget === null
            ? messages.budget.none
            : fill(messages.budget.planned, { amount: formatMoney(budget) })}
        </Typography>
      </CardContent>
    </Card>
  )
}
