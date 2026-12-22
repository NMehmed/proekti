import { useCallback, useState } from 'react'
import {
  Alert,
  Box,
  Button,
  List,
  ListItemText,
  Stack,
  TextField,
  Typography,
} from '@mui/material'
import * as api from '../api/endpoints'
import { describeFailure } from '../api/client'
import { useLoad } from '../api/useLoad'
import { formatMoment } from '../format'
import { messages } from '../messages'
import { nameWithUsername } from '../user'

interface TaskCommentsProps {
  projectId: number
  taskId: number
  // Whether this user may say something about the task.
  canComment: boolean
  // Called once a comment was added, since that is an activity in the project.
  onAdded: () => void
}

// What has been said about a task, oldest first, and the place to say something.
export function TaskComments({
  projectId,
  taskId,
  canComment,
  onAdded,
}: TaskCommentsProps) {
  const [text, setText] = useState('')
  const [message, setMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const loadComments = useCallback(
    () => api.listTaskComments(projectId, taskId),
    [projectId, taskId],
  )
  const { data: comments, error, reload } = useLoad(loadComments, String(taskId))

  async function handleAdd() {
    setSubmitting(true)
    setMessage('')
    try {
      await api.addTaskComment(projectId, taskId, text)
      setText('')
      reload()
      onAdded()
    } catch (reason) {
      setMessage(describeFailure(reason).message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Stack spacing={1.5}>
      <Typography sx={{ fontWeight: 'medium' }}>
        {messages.tasks.comments.title}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {comments?.length === 0 && (
        <Typography color="text.secondary">
          {messages.tasks.comments.none}
        </Typography>
      )}
      {comments && comments.length > 0 && (
        <List disablePadding>
          {comments.map((comment) => {
            // A comment stays after its author's account is gone, and then says so.
            const author = comment.author
              ? nameWithUsername(comment.author)
              : messages.common.deletedAccount
            return (
              <ListItemText
                key={comment.id}
                primary={comment.text}
                secondary={`${author} · ${formatMoment(comment.created_at)}`}
                // A comment keeps the line breaks it was written with.
                slotProps={{ primary: { sx: { whiteSpace: 'pre-wrap' } } }}
                sx={{ mb: 1.5 }}
              />
            )
          })}
        </List>
      )}
      {canComment && (
        <Box>
          <TextField
            label={messages.tasks.comments.label}
            value={text}
            onChange={(event) => setText(event.target.value)}
            multiline
            minRows={2}
            maxRows={6}
            fullWidth
            error={Boolean(message)}
            helperText={message}
          />
          {/* Not a form of its own: the window around it is one already. */}
          <Button
            variant="outlined"
            sx={{ mt: 1 }}
            disabled={submitting || !text.trim()}
            onClick={handleAdd}
          >
            {messages.tasks.comments.add}
          </Button>
        </Box>
      )}
    </Stack>
  )
}
