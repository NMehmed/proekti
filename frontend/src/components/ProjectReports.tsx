import {
  Avatar,
  Box,
  Card,
  CardContent,
  CardHeader,
  Chip,
  Divider,
  List,
  ListItem,
  ListItemAvatar,
  ListItemButton,
  ListItemText,
  Stack,
  Typography,
} from '@mui/material'
import type { ParticipantReports, Reports, WaitingReport } from '../api/types'
import { formatMoment } from '../format'
import { fill, messages } from '../messages'
import { fullName, nameWithUsername } from '../user'
import { StatusChip } from './StatusChip'
import { TaskReviewChip } from './TaskReviewChip'

interface ProjectReportsProps {
  reports: Reports
  // Called with the task somebody presses, to read its report and answer it there.
  onOpenTask: (taskId: number) => void
}

// A report as its author wrote it; a long one is cut short here.
function ReportText({ text }: { text: string }) {
  return (
    <Typography
      variant="body2"
      color="text.secondary"
      sx={{
        whiteSpace: 'pre-wrap',
        display: '-webkit-box',
        WebkitLineClamp: 3,
        WebkitBoxOrient: 'vertical',
        overflow: 'hidden',
      }}
    >
      {text}
    </Typography>
  )
}

// A finished task that waits for the lead, with the report they are to read.
function WaitingTask({
  waiting,
  onOpenTask,
}: {
  waiting: WaitingReport
  onOpenTask: (taskId: number) => void
}) {
  const who = waiting.assignee
    ? nameWithUsername(waiting.assignee)
    : messages.tasks.noAssignee
  return (
    <ListItem disableGutters sx={{ pr: 0 }}>
      <ListItemButton
        onClick={() => onOpenTask(waiting.task_id)}
        sx={{ flex: '1 1 auto', minWidth: 0, pr: 0 }}
      >
        <Stack spacing={0.5} sx={{ flex: '1 1 auto', minWidth: 0 }}>
          <ListItemText
            primary={waiting.title}
            secondary={`${messages.tasks.assignee}: ${who} · ${fill(
              messages.tasks.sentForReviewOn,
              { moment: formatMoment(waiting.review_requested_at) },
            )}`}
            slotProps={{ secondary: { noWrap: true } }}
          />
          <ReportText text={waiting.report} />
        </Stack>
      </ListItemButton>
    </ListItem>
  )
}

// A participant of the project and their latest report, or the lack of one.
function ParticipantRow({
  participant,
  onOpenTask,
}: {
  participant: ParticipantReports
  onOpenTask: (taskId: number) => void
}) {
  const { user, latest_report: latest } = participant
  return (
    <ListItem disableGutters sx={{ gap: 1.5, pr: 0 }}>
      {latest ? (
        // The report is read in full, and answered, in the window of its task.
        <ListItemButton
          onClick={() => onOpenTask(latest.task_id)}
          sx={{ flex: '1 1 auto', minWidth: 0, pr: 0 }}
        >
          <ListItemAvatar>
            <Avatar>{fullName(user).slice(0, 1).toUpperCase()}</Avatar>
          </ListItemAvatar>
          <Stack spacing={0.5} sx={{ flex: '1 1 auto', minWidth: 0 }}>
            <ListItemText
              primary={nameWithUsername(user)}
              secondary={fill(messages.reports.reportedOn, {
                title: latest.title,
                moment: formatMoment(latest.report_at),
              })}
              slotProps={{ secondary: { noWrap: true } }}
            />
            <ReportText text={latest.report} />
          </Stack>
        </ListItemButton>
      ) : (
        <Box sx={{ display: 'flex', alignItems: 'center', flex: '1 1 auto', minWidth: 0 }}>
          <ListItemAvatar>
            <Avatar>{fullName(user).slice(0, 1).toUpperCase()}</Avatar>
          </ListItemAvatar>
          <ListItemText
            primary={nameWithUsername(user)}
            // Whoever has tasks still owes a report; whoever has none owes nothing.
            secondary={
              participant.task_count > 0
                ? fill(messages.members.tasksCount, {
                    count: String(participant.task_count),
                  })
                : messages.members.noTasks
            }
          />
        </Box>
      )}
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
        {latest ? (
          <>
            <TaskReviewChip task={latest} />
            <StatusChip status={latest.status} />
          </>
        ) : (
          participant.task_count > 0 && (
            <Chip
              size="small"
              color="warning"
              variant="outlined"
              label={messages.reports.noReport}
            />
          )
        )}
      </Stack>
    </ListItem>
  )
}

// The lead's overview of the reports in a project: on top the tasks that wait
// for their decision, below the latest report of every participant.
export function ProjectReports({ reports, onOpenTask }: ProjectReportsProps) {
  return (
    <Card>
      <CardHeader title={messages.reports.title} />
      <Divider />
      <CardContent>
        <Stack spacing={2}>
          <Stack spacing={0.5}>
            <Typography sx={{ fontWeight: 'medium' }}>
              {messages.reports.waiting}
            </Typography>
            {reports.waiting.length === 0 ? (
              <Typography color="text.secondary">
                {messages.tasks.noneForReview}
              </Typography>
            ) : (
              <List disablePadding>
                {reports.waiting.map((waiting) => (
                  <WaitingTask
                    key={waiting.task_id}
                    waiting={waiting}
                    onOpenTask={onOpenTask}
                  />
                ))}
              </List>
            )}
          </Stack>
          <Divider />
          <Stack spacing={0.5}>
            <Typography sx={{ fontWeight: 'medium' }}>
              {messages.reports.latest}
            </Typography>
            <List disablePadding>
              {reports.participants.map((participant) => (
                <ParticipantRow
                  key={participant.id}
                  participant={participant}
                  onOpenTask={onOpenTask}
                />
              ))}
            </List>
          </Stack>
        </Stack>
      </CardContent>
    </Card>
  )
}
