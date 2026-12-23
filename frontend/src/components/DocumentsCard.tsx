import { Fragment, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  CardContent,
  CardHeader,
  Divider,
  List,
  ListItem,
  ListItemIcon,
  ListItemText,
  Stack,
  Typography,
} from '@mui/material'
import Delete from '@mui/icons-material/Delete'
import Download from '@mui/icons-material/Download'
import InsertDriveFileOutlined from '@mui/icons-material/InsertDriveFileOutlined'
import Upload from '@mui/icons-material/Upload'
import * as api from '../api/endpoints'
import { errorMessage } from '../api/client'
import type { ProjectDocument } from '../api/types'
import { formatMoment, formatSize } from '../format'
import { fill, messages } from '../messages'
import { nameWithUsername } from '../user'

// One document of the project: its name, its size and who uploaded it when.
function DocumentRow({
  document,
  canDelete,
  downloading,
  onDownload,
  onDelete,
}: {
  document: ProjectDocument
  canDelete: boolean
  downloading: boolean
  onDownload: (document: ProjectDocument) => void
  onDelete: (document: ProjectDocument) => void
}) {
  const uploadedOn = formatMoment(document.created_at)
  return (
    <ListItem disableGutters sx={{ gap: 1.5, py: 1, flexWrap: 'wrap' }}>
      <ListItemIcon sx={{ minWidth: 'auto' }}>
        <InsertDriveFileOutlined />
      </ListItemIcon>
      <ListItemText
        primary={document.name}
        secondary={`${formatSize(document.size)} · ${
          document.uploaded_by
            ? fill(messages.documents.uploadedBy, {
                name: nameWithUsername(document.uploaded_by),
                moment: uploadedOn,
              })
            : fill(messages.documents.uploadedOn, { moment: uploadedOn })
        }`}
        // A long name breaks anywhere, instead of running under the buttons.
        sx={{ minWidth: 160, overflowWrap: 'anywhere' }}
      />
      <Stack direction="row" spacing={1} sx={{ ml: 'auto' }}>
        <Button
          size="small"
          startIcon={<Download />}
          disabled={downloading}
          onClick={() => onDownload(document)}
        >
          {messages.documents.download}
        </Button>
        {canDelete && (
          <Button
            size="small"
            color="error"
            startIcon={<Delete />}
            onClick={() => onDelete(document)}
          >
            {messages.common.delete}
          </Button>
        )}
      </Stack>
    </ListItem>
  )
}

interface DocumentsCardProps {
  documents: ProjectDocument[]
  // Whether this user may add a document: whoever works in the project.
  canAdd: boolean
  // Whether this user may take a given document away: its uploader or the
  // project's own lead.
  canDelete: (document: ProjectDocument) => boolean
  onAdd: () => void
  onDelete: (document: ProjectDocument) => void
}

// The files of the project, newest first, for everybody who sees the project
// to download.
export function DocumentsCard({
  documents,
  canAdd,
  canDelete,
  onAdd,
  onDelete,
}: DocumentsCardProps) {
  const [downloading, setDownloading] = useState<number | null>(null)
  const [message, setMessage] = useState('')

  // The browser offers to save the file under its name.
  async function download(document: ProjectDocument) {
    setDownloading(document.id)
    setMessage('')
    try {
      await api.downloadDocument(document.project_id, document)
    } catch (reason) {
      setMessage(errorMessage(reason))
    } finally {
      setDownloading(null)
    }
  }

  return (
    <Card>
      <CardHeader
        title={messages.documents.title}
        // The actions drop under the title when the card is too narrow for both.
        sx={{ flexWrap: 'wrap', rowGap: 1, '& .MuiCardHeader-action': { m: 0 } }}
        action={
          canAdd && (
            <Button startIcon={<Upload />} onClick={onAdd}>
              {messages.documents.uploadDocument}
            </Button>
          )
        }
      />
      <CardContent>
        <Stack spacing={2}>
          {message && <Alert severity="error">{message}</Alert>}
          {documents.length === 0 ? (
            <Typography color="text.secondary">
              {messages.documents.noDocuments}
            </Typography>
          ) : (
            <List disablePadding>
              {documents.map((document, index) => (
                <Fragment key={document.id}>
                  {index > 0 && <Divider component="li" />}
                  <DocumentRow
                    document={document}
                    canDelete={canDelete(document)}
                    downloading={downloading === document.id}
                    onDownload={download}
                    onDelete={onDelete}
                  />
                </Fragment>
              ))}
            </List>
          )}
        </Stack>
      </CardContent>
    </Card>
  )
}
