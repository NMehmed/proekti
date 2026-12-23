import { useState, type ChangeEvent, type FormEvent } from 'react'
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
import Upload from '@mui/icons-material/Upload'
import * as api from '../api/endpoints'
import { describeFailure } from '../api/client'
import { formatSize } from '../format'
import { fill, messages } from '../messages'

// What the server says of a file it does not take, in Bulgarian; anything
// else is said as the server said it.
function saidOfFile(text: string): string {
  if (text === 'The file is too big.') {
    return fill(messages.documents.tooBig, { size: formatSize(api.DOCUMENT_MAX_BYTES) })
  }
  if (text === 'This kind of file is not taken.') return messages.documents.refusedKind
  return text
}

interface DocumentUploadDialogProps {
  projectId: number
  onClose: () => void
  // Called once the file is among the project's documents.
  onUploaded: () => void
}

// It is shown only while open, so that it always starts without a file.
export function DocumentUploadDialog({
  projectId,
  onClose,
  onUploaded,
}: DocumentUploadDialogProps) {
  const [file, setFile] = useState<File | null>(null)
  const [name, setName] = useState('')
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)
  // Known before sending, so that a file too big is not sent at all.
  const tooBig = file !== null && file.size > api.DOCUMENT_MAX_BYTES
  const limit = formatSize(api.DOCUMENT_MAX_BYTES)

  function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    setFile(event.target.files?.[0] ?? null)
    // The field is emptied, so that choosing the same file again is a change.
    event.target.value = ''
    setMessage('')
    setFieldErrors({})
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file) return
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    const form = new FormData()
    form.append('file', file)
    // Without a name, the file is listed under its own.
    if (name.trim() !== '') form.append('name', name.trim())
    try {
      await api.uploadDocument(projectId, form)
      onUploaded()
      onClose()
    } catch (reason) {
      const failure = describeFailure(reason)
      const fileError = failure.fieldErrors.file
      if (fileError) failure.fieldErrors.file = saidOfFile(fileError)
      setMessage(failure.message)
      setFieldErrors(failure.fieldErrors)
      setSubmitting(false)
    }
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{messages.documents.uploadTitle}</DialogTitle>
      <Box component="form" onSubmit={handleSubmit} noValidate>
        <DialogContent>
          <Stack spacing={2}>
            {message && <Alert severity="error">{message}</Alert>}
            <Stack spacing={1}>
              {/* The button stands for the field that chooses the file. */}
              <Button variant="outlined" component="label" startIcon={<Upload />}>
                {messages.documents.chooseFile}
                <input type="file" hidden onChange={chooseFile} />
              </Button>
              {file && (
                <Typography color={tooBig ? 'error' : 'text.secondary'}>
                  {fill(messages.documents.chosen, {
                    name: file.name,
                    size: formatSize(file.size),
                  })}
                </Typography>
              )}
              {tooBig && (
                <Typography color="error">
                  {fill(messages.documents.tooBig, { size: limit })}
                </Typography>
              )}
              {fieldErrors.file && (
                <Typography color="error">{fieldErrors.file}</Typography>
              )}
              <Typography color="text.secondary">
                {fill(messages.documents.limit, { size: limit })}
              </Typography>
            </Stack>
            <TextField
              label={messages.documents.name}
              value={name}
              onChange={(event) => setName(event.target.value)}
              fullWidth
              error={Boolean(fieldErrors.name)}
              helperText={fieldErrors.name || messages.documents.nameHint}
              // As many letters as the server keeps.
              slotProps={{ htmlInput: { maxLength: 200 } }}
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} color="inherit">
            {messages.common.cancel}
          </Button>
          {/* Nothing can be sent before a file is chosen, nor one too big. */}
          <Button
            type="submit"
            variant="contained"
            disabled={file === null || tooBig || submitting}
          >
            {messages.documents.upload}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  )
}
