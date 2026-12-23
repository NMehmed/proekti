import { useState } from 'react'
import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Stack,
  Typography,
} from '@mui/material'
import * as api from '../api/endpoints'
import { errorMessage } from '../api/client'
import type { BudgetItem } from '../api/types'
import { formatMoney } from '../format'
import { fill, messages } from '../messages'

interface BudgetItemDeleteDialogProps {
  item: BudgetItem
  onClose: () => void
  // Called once the line is gone.
  onDeleted: () => void
}

// Deleting cannot be undone, so the person is asked first; the history keeps the name.
export function BudgetItemDeleteDialog({
  item,
  onClose,
  onDeleted,
}: BudgetItemDeleteDialogProps) {
  const [message, setMessage] = useState('')
  const [deleting, setDeleting] = useState(false)

  async function handleDelete() {
    setDeleting(true)
    setMessage('')
    try {
      await api.deleteBudgetItem(item.project_id, item.id)
      onDeleted()
    } catch (reason) {
      setMessage(errorMessage(reason))
      setDeleting(false)
    }
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>{messages.budget.deleteItemTitle}</DialogTitle>
      <DialogContent>
        <Stack spacing={2}>
          {message && <Alert severity="error">{message}</Alert>}
          <Typography>
            {fill(messages.budget.deleteItemQuestion, {
              name: item.name,
              amount: formatMoney(item.amount),
            })}
          </Typography>
        </Stack>
      </DialogContent>
      <DialogActions>
        {/* The safe answer has the focus: Enter does not delete. */}
        <Button onClick={onClose} color="inherit" autoFocus>
          {messages.common.cancel}
        </Button>
        <Button
          variant="contained"
          color="error"
          disabled={deleting}
          onClick={handleDelete}
        >
          {messages.common.delete}
        </Button>
      </DialogActions>
    </Dialog>
  )
}
