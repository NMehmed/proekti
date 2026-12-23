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
import type { BudgetItem } from '../api/types'
import { formatMoney, parseMoney } from '../format'
import { fill, messages } from '../messages'

interface BudgetItemDialogProps {
  projectId: number
  // The line being changed; null while a new one is being added.
  item: BudgetItem | null
  onClose: () => void
  onSaved: () => void
}

// It is shown only while open, so that the form always starts from the line.
export function BudgetItemDialog({
  projectId,
  item,
  onClose,
  onSaved,
}: BudgetItemDialogProps) {
  const [name, setName] = useState(item?.name ?? '')
  // The sum as a person writes it, with a comma before the cents.
  const [amount, setAmount] = useState(item ? item.amount.replace('.', ',') : '')
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)
  const sum = parseMoney(amount)
  const unchanged = item !== null && name === item.name && sum === item.amount
  // A line costs something, and a sum that is no sum is said so at once, while
  // it is written; an empty field waits to be spoken of until saving is tried.
  const sumProblem =
    sum === null
      ? amount.trim() === ''
        ? ''
        : messages.budget.notASum
      : sum === '0.00'
        ? messages.budget.sumAboveZero
        : ''

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (name.trim() === '' || sum === null || sum === '0.00') {
      setFieldErrors({
        name: name.trim() === '' ? messages.budget.nameNeeded : '',
        amount:
          sum === null
            ? amount.trim() === ''
              ? messages.budget.sumNeeded
              : messages.budget.notASum
            : messages.budget.sumAboveZero,
      })
      return
    }
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    const payload = { name, amount: sum }
    try {
      if (item) {
        await api.updateBudgetItem(projectId, item.id, payload)
      } else {
        await api.createBudgetItem(projectId, payload)
      }
      onSaved()
      onClose()
    } catch (reason) {
      const failure = describeFailure(reason)
      setMessage(failure.message)
      setFieldErrors(failure.fieldErrors)
      setSubmitting(false)
    }
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>
        {item ? messages.budget.editItem : messages.budget.addItem}
      </DialogTitle>
      <Box component="form" onSubmit={handleSubmit} noValidate>
        <DialogContent>
          <Stack spacing={2}>
            {message && <Alert severity="error">{message}</Alert>}
            <TextField
              label={messages.budget.itemName}
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
              autoFocus
              fullWidth
              error={Boolean(fieldErrors.name)}
              helperText={fieldErrors.name}
              // As many letters as the server keeps.
              slotProps={{ htmlInput: { maxLength: 200 } }}
            />
            <TextField
              label={messages.budget.amount}
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              required
              fullWidth
              // The keyboard of a phone offers digits and a comma then.
              slotProps={{ htmlInput: { inputMode: 'decimal' } }}
              error={Boolean(fieldErrors.amount) || Boolean(sumProblem)}
              helperText={fieldErrors.amount || sumProblem || messages.budget.amountHint}
            />
            {/* The reading of the sum is shown while it is written. */}
            {sum !== null && sum !== '0.00' && (
              <Typography color="text.secondary">
                {fill(messages.budget.willBe, { amount: formatMoney(sum) })}
              </Typography>
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} color="inherit">
            {messages.common.cancel}
          </Button>
          {/* A line sent as it already is saves nothing. */}
          <Button type="submit" variant="contained" disabled={submitting || unchanged}>
            {messages.common.save}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  )
}
