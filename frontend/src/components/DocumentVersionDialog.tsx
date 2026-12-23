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
import type { ProjectDocument } from '../api/types'
import { endingOf, saidOfFile } from '../documents'
import { formatSize } from '../format'
import { fill, messages } from '../messages'

interface DocumentVersionDialogProps {
  // The document that gets a newer version: its newest version as listed.
  document: ProjectDocument
  onClose: () => void
  // Called once the new version is the document's newest.
  onUploaded: () => void
}

// It is shown only while open, so that it always starts without a file.
export function DocumentVersionDialog({
  document,
  onClose,
  onUploaded,
}: DocumentVersionDialogProps) {
  const [file, setFile] = useState<File | null>(null)
  const [note, setNote] = useState('')
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)
  // Known before sending, so that such a file is not sent at all. The document
  // keeps its name, so the new file has to be of its kind.
  const tooBig = file !== null && file.size > api.DOCUMENT_MAX_BYTES
  const otherKind = file !== null && endingOf(file.name) !== endingOf(document.name)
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
    // What changed is what the others read, so it cannot be left out.
    if (note.trim() === '') {
      setFieldErrors({ note: messages.documents.noteNeeded })
      return
    }
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    const form = new FormData()
    form.append('file', file)
    form.append('note', note.trim())
    try {
      await api.addDocumentVersion(document.project_id, document.id, form)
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
      <DialogTitle>
        {fill(messages.documents.newVersionTitle, { name: document.name })}
      </DialogTitle>
      <Box component="form" onSubmit={handleSubmit} noValidate>
        <DialogContent>
          <Stack spacing={2}>
            {message && <Alert severity="error">{message}</Alert>}
            <Typography color="text.secondary">
              {fill(messages.documents.versionNow, {
                current: String(document.version),
                next: String(document.version + 1),
              })}
            </Typography>
            <Stack spacing={1}>
              {/* The button stands for the field that chooses the file. */}
              <Button variant="outlined" component="label" startIcon={<Upload />}>
                {messages.documents.chooseFile}
                <input type="file" hidden onChange={chooseFile} />
              </Button>
              {file && (
                <Typography color={tooBig || otherKind ? 'error' : 'text.secondary'}>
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
              {otherKind && (
                <Typography color="error">
                  {fill(messages.documents.otherKind, { ending: endingOf(document.name) })}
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
              label={messages.documents.note}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              required
              autoFocus
              fullWidth
              multiline
              minRows={2}
              maxRows={4}
              error={Boolean(fieldErrors.note)}
              helperText={fieldErrors.note || messages.documents.noteHint}
              // As many letters as the server keeps.
              slotProps={{ htmlInput: { maxLength: api.DOCUMENT_NOTE_MAX } }}
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} color="inherit">
            {messages.common.cancel}
          </Button>
          {/* Nothing can be sent before a file is chosen, nor one too big or of another kind. */}
          <Button
            type="submit"
            variant="contained"
            disabled={file === null || tooBig || otherKind || submitting}
          >
            {messages.documents.upload}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  )
}
