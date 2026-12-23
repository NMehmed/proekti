import { Fragment } from 'react'
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  Divider,
  List,
  ListItem,
  ListItemText,
  Stack,
  Typography,
} from '@mui/material'
import Add from '@mui/icons-material/Add'
import Delete from '@mui/icons-material/Delete'
import Edit from '@mui/icons-material/Edit'
import type { Budget, BudgetItem, ProjectWithRole } from '../api/types'
import { formatMoney, formatMoment } from '../format'
import { fill, messages } from '../messages'
import { nameWithUsername } from '../user'

// One line of the budget: what it is for, what it costs, and who changed it last.
function BudgetItemRow({
  item,
  canEdit,
  onChange,
  onDelete,
}: {
  item: BudgetItem
  canEdit: boolean
  onChange: (item: BudgetItem) => void
  onDelete: (item: BudgetItem) => void
}) {
  const changedOn = formatMoment(item.updated_at)
  return (
    <ListItem disableGutters sx={{ gap: 1.5, py: 1, flexWrap: 'wrap' }}>
      <ListItemText
        primary={item.name}
        secondary={
          item.updated_by
            ? fill(messages.budget.changedBy, {
                name: nameWithUsername(item.updated_by),
                moment: changedOn,
              })
            : fill(messages.budget.changedByNobody, { moment: changedOn })
        }
        // Enough for a name, so that the sum is not pushed off a narrow card.
        sx={{ minWidth: 160 }}
      />
      {/* The sum stays on one line. */}
      <Typography sx={{ ml: 'auto', whiteSpace: 'nowrap' }}>
        {formatMoney(item.amount)}
      </Typography>
      {canEdit && (
        <Stack direction="row" spacing={1}>
          <Button size="small" startIcon={<Edit />} onClick={() => onChange(item)}>
            {messages.budget.change}
          </Button>
          <Button
            size="small"
            color="error"
            startIcon={<Delete />}
            onClick={() => onDelete(item)}
          >
            {messages.common.delete}
          </Button>
        </Stack>
      )}
    </ListItem>
  )
}

interface BudgetCardProps {
  // The project as it is now: it says what was planned.
  project: ProjectWithRole
  budget: Budget
  // Whether this user is the project's own lead, who says what is foreseen.
  canManage: boolean
  // Whether this user may add, change and remove the lines: whoever works in the project.
  canEdit: boolean
  onPlannedChange: () => void
  onAdd: () => void
  onChange: (item: BudgetItem) => void
  onDelete: (item: BudgetItem) => void
}

// What was planned, the lines of the budget, what they come to and what is left,
// for everybody who sees the project to read.
export function BudgetCard({
  project,
  budget,
  canManage,
  canEdit,
  onPlannedChange,
  onAdd,
  onChange,
  onDelete,
}: BudgetCardProps) {
  const planned = project.planned_budget
  const remaining = budget.remaining
  // Spoken of without its minus sign, as the amount gone over.
  const overBy = remaining !== null && remaining.startsWith('-')
  return (
    <Card>
      <CardHeader
        title={messages.budget.title}
        // The actions drop under the title when the card is too narrow for both.
        sx={{ flexWrap: 'wrap', rowGap: 1, '& .MuiCardHeader-action': { m: 0 } }}
        action={
          canManage && (
            <Button startIcon={<Edit />} onClick={onPlannedChange}>
              {planned === null ? messages.budget.set : messages.budget.change}
            </Button>
          )
        }
      />
      <CardContent>
        <Stack spacing={2}>
          <Typography sx={{ color: planned === null ? 'text.secondary' : undefined }}>
            {planned === null
              ? messages.budget.none
              : fill(messages.budget.planned, { amount: formatMoney(planned) })}
          </Typography>
          <Divider />
          {/* The button stands alone, on the left: it says by itself what it adds. */}
          {canEdit && (
            <Stack direction="row">
              <Button
                size="small"
                variant="outlined"
                startIcon={<Add />}
                onClick={onAdd}
              >
                {messages.budget.addItem}
              </Button>
            </Stack>
          )}
          {budget.items.length === 0 ? (
            <Typography color="text.secondary">{messages.budget.noItems}</Typography>
          ) : (
            <List disablePadding>
              {budget.items.map((item, index) => (
                <Fragment key={item.id}>
                  {index > 0 && <Divider component="li" />}
                  <BudgetItemRow
                    item={item}
                    canEdit={canEdit}
                    onChange={onChange}
                    onDelete={onDelete}
                  />
                </Fragment>
              ))}
            </List>
          )}
          <Divider />
          <Typography sx={{ fontWeight: 'medium' }}>
            {fill(messages.budget.total, { amount: formatMoney(budget.total) })}
          </Typography>
          {/* Nothing is said about what is left while nothing was planned. */}
          {remaining !== null && (
            <Typography color={overBy ? 'error' : 'text.secondary'}>
              {overBy
                ? fill(messages.budget.overBudget, {
                    amount: formatMoney(remaining.slice(1)),
                  })
                : fill(messages.budget.remaining, { amount: formatMoney(remaining) })}
            </Typography>
          )}
        </Stack>
      </CardContent>
    </Card>
  )
}
