import Box from '@mui/material/Box'
import LinearProgress from '@mui/material/LinearProgress'
import Typography from '@mui/material/Typography'
import type { SxProps } from '@mui/material/styles'
import { fill, messages } from '../messages'

// How far the project is: the share of its tasks that are finished.
export function ProjectProgress({
  progress,
  sx,
}: {
  progress: number
  sx?: SxProps
}) {
  return (
    <Box sx={sx}>
      <LinearProgress variant="determinate" value={progress} />
      <Typography
        variant="caption"
        color="text.secondary"
        sx={{ display: 'block', mt: 0.5 }}
      >
        {fill(messages.projects.progress, { percent: String(progress) })}
      </Typography>
    </Box>
  )
}
