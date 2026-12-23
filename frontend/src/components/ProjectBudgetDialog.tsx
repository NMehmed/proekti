import { useState, type FormEvent } from 'react'
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Stack,
  TextField,
  Typography,
} from '@mui/material'
import * as api from '../api/endpoints'
import { describeFailure } from '../api/client'
import type { ProjectWithRole } from '../api/types'
import { formatMoney, parseMoney } from '../format'
import { fill, messages } from '../messages'

interface ProjectBudgetDialogProps {
  // The project as it is now; the form starts from its budget.
  project: ProjectWithRole
  onClose: () => void
  onSaved: () => void
}

// It is shown only while open, so that the form always starts from the project.
export function ProjectBudgetDialog({
  project,
  onClose,
  onSaved,
}: ProjectBudgetDialogProps) {
  // The sum as a person writes it, with a comma before the cents.
  const [amount, setAmount] = useState(project.planned_budget?.replace('.', ',') ?? '')
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)
  const sum = parseMoney(amount)
  // Something is written, but it is no sum; said at once, while it is written.
  const notASum = amount.trim() !== '' && sum === null

  // Saves the budget; null takes it away.
  async function save(plannedBudget: string | null) {
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    try {
      await api.updateProjectBudget(project.id, { planned_budget: plannedBudget })
      onSaved()
      onClose()
    } catch (reason) {
      const failure = describeFailure(reason)
      setMessage(failure.message)
      setFieldErrors(failure.fieldErrors)
      setSubmitting(false)
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    // The button waits for a sum, and the Enter key gets the same answer.
    if (sum === null) {
      setFieldErrors({ planned_budget: messages.budget.notASum })
      return
    }
    save(sum)
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{messages.budget.title}</DialogTitle>
      <Box component="form" onSubmit={handleSubmit} noValidate>
        <DialogContent>
          <Stack spacing={2}>
            {message && <Alert severity="error">{message}</Alert>}
            <TextField
              label={messages.budget.amount}
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              // The keyboard of a phone offers digits and a comma then.
              slotProps={{ htmlInput: { inputMode: 'decimal' } }}
              autoFocus
              fullWidth
              error={Boolean(fieldErrors.planned_budget) || notASum}
              helperText={
                fieldErrors.planned_budget ||
                (notASum ? messages.budget.notASum : messages.budget.amountHint)
              }
            />
            {/* The reading of the sum is shown while it is written. */}
            {sum !== null && (
              <Typography color="text.secondary">
                {fill(messages.budget.willBe, { amount: formatMoney(sum) })}
              </Typography>
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          {project.planned_budget !== null && (
            <>
              <Button color="error" disabled={submitting} onClick={() => save(null)}>
                {messages.budget.remove}
              </Button>
              <Box sx={{ flex: 1 }} />
            </>
          )}
          <Button onClick={onClose} color="inherit">
            {messages.common.cancel}
          </Button>
          {/* A sum that is no sum, or the one the project already has, saves nothing. */}
          <Button
            type="submit"
            variant="contained"
            disabled={submitting || sum === null || sum === project.planned_budget}
          >
            {messages.common.save}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  )
}
