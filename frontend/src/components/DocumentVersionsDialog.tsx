import { Fragment, useCallback, useState } from 'react'
import {
  Alert,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  List,
  ListItem,
  Stack,
  Typography,
} from '@mui/material'
import Download from '@mui/icons-material/Download'
import * as api from '../api/endpoints'
import { errorMessage } from '../api/client'
import { useLoad } from '../api/useLoad'
import type { ProjectDocument } from '../api/types'
import { formatMoment, formatSize } from '../format'
import { fill, messages } from '../messages'
import { nameWithUsername } from '../user'

interface DocumentVersionsDialogProps {
  // The document whose versions are read; each of them is downloaded under its name.
  document: ProjectDocument
  onClose: () => void
}

// Every version of a document, newest first, each with what changed and each
// to be downloaded by itself. It is shown only while open, so that the versions
// are read anew each time.
export function DocumentVersionsDialog({ document, onClose }: DocumentVersionsDialogProps) {
  const [downloading, setDownloading] = useState<number | null>(null)
  const [message, setMessage] = useState('')
  const loadVersions = useCallback(
    () => api.listDocumentVersions(document.project_id, document.id),
    [document.project_id, document.id],
  )
  const { data: versions, error, reload } = useLoad(loadVersions, String(document.id))

  // The browser offers to save the version's file under the document's name.
  async function download(versionId: number) {
    setDownloading(versionId)
    setMessage('')
    try {
      await api.downloadDocument(document.project_id, versionId, document.name)
    } catch (reason) {
      setMessage(errorMessage(reason))
    } finally {
      setDownloading(null)
    }
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>
        {fill(messages.documents.versionsTitle, { name: document.name })}
      </DialogTitle>
      <DialogContent>
        <Stack spacing={2}>
          {message && <Alert severity="error">{message}</Alert>}
          {error && (
            <Alert
              severity="error"
              action={
                <Button color="inherit" size="small" onClick={reload}>
                  {messages.common.retry}
                </Button>
              }
            >
              {error}
            </Alert>
          )}
          {!versions && !error && (
            <Typography color="text.secondary">{messages.common.loading}</Typography>
          )}
          {versions && (
            <List disablePadding>
              {versions.map((version, index) => (
                <Fragment key={version.id}>
                  {index > 0 && <Divider component="li" />}
                  <ListItem
                    disableGutters
                    sx={{ gap: 1.5, py: 1.5, flexWrap: 'wrap', alignItems: 'flex-start' }}
                  >
                    <Stack sx={{ flex: '1 1 auto', minWidth: 160, overflowWrap: 'anywhere' }}>
                      <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                        <Typography sx={{ fontWeight: 'medium' }}>
                          {fill(messages.documents.version, {
                            number: String(version.version),
                          })}
                        </Typography>
                        {/* The first of the list is the document as it is now. */}
                        {index === 0 && (
                          <Chip
                            label={messages.documents.currentVersion}
                            size="small"
                            color="primary"
                          />
                        )}
                      </Stack>
                      <Typography variant="body2" color="text.secondary">
                        {`${formatSize(version.size)} · ${
                          version.uploaded_by
                            ? fill(messages.documents.versionUploadedBy, {
                                name: nameWithUsername(version.uploaded_by),
                                moment: formatMoment(version.created_at),
                              })
                            : fill(messages.documents.versionUploadedOn, {
                                moment: formatMoment(version.created_at),
                              })
                        }`}
                      </Typography>
                      {/* What changed is said by whoever uploaded the version; the first changed nothing. */}
                      <Typography
                        variant="body2"
                        color={version.note ? undefined : 'text.secondary'}
                      >
                        {version.note || messages.documents.firstVersion}
                      </Typography>
                    </Stack>
                    <Button
                      size="small"
                      startIcon={<Download />}
                      disabled={downloading === version.id}
                      onClick={() => download(version.id)}
                    >
                      {messages.documents.download}
                    </Button>
                  </ListItem>
                </Fragment>
              ))}
            </List>
          )}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} autoFocus>
          {messages.common.close}
        </Button>
      </DialogActions>
    </Dialog>
  )
}
