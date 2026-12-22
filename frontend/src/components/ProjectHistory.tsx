import { Fragment, useState } from 'react'
import {
  Box,
  Button,
  Card,
  CardContent,
  CardHeader,
  Divider,
  List,
  ListItem,
  Stack,
  Typography,
} from '@mui/material'
import type { Action } from '../api/types'
import { formatMoment } from '../format'
import { describeAction } from '../historyText'
import { messages } from '../messages'
import { nameWithUsername } from '../user'

// How many entries the card shows before it offers the older ones.
const PAGE = 20

// A changed text is cut short here; the whole of it is where it was written.
const kept = {
  whiteSpace: 'pre-wrap',
  display: '-webkit-box',
  WebkitLineClamp: 3,
  WebkitBoxOrient: 'vertical',
  overflow: 'hidden',
} as const

// What was done in the project, newest first. It is only read, never changed.
export function ProjectHistory({ actions }: { actions: Action[] }) {
  const [shown, setShown] = useState(PAGE)
  return (
    <Card>
      <CardHeader title={messages.history.title} />
      <Divider />
      {actions.length === 0 ? (
        <CardContent>
          <Typography color="text.secondary">{messages.history.empty}</Typography>
        </CardContent>
      ) : (
        <>
          <List disablePadding>
            {actions.slice(0, shown).map((action, index) => {
              const { what, changes } = describeAction(action)
              return (
                <Fragment key={action.id}>
                  {index > 0 && <Divider component="li" />}
                  <ListItem disableGutters sx={{ display: 'block', px: 2, py: 1.5 }}>
                    <Stack spacing={0.5}>
                      <Typography variant="body2" color="text.secondary">
                        {`${formatMoment(action.created_at)} · ${
                          action.actor
                            ? nameWithUsername(action.actor)
                            : messages.history.deletedAccount
                        }`}
                      </Typography>
                      <Typography variant="body2">{what}</Typography>
                      {changes.map((change, at) => (
                        <Typography
                          key={at}
                          variant="body2"
                          color="text.secondary"
                          sx={kept}
                        >
                          {change}
                        </Typography>
                      ))}
                    </Stack>
                  </ListItem>
                </Fragment>
              )
            })}
          </List>
          {actions.length > shown && (
            <Box sx={{ px: 2, pb: 2 }}>
              <Button onClick={() => setShown(shown + PAGE)}>
                {messages.history.older}
              </Button>
            </Box>
          )}
        </>
      )}
    </Card>
  )
}
