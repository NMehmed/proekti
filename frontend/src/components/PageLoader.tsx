import { Box, CircularProgress } from '@mui/material'
import { messages } from '../messages'

// A centred spinner for a page or a section that is still loading.
export function PageLoader({ fullHeight = false }: { fullHeight?: boolean }) {
  return (
    <Box
      sx={{
        display: 'grid',
        placeItems: 'center',
        minHeight: fullHeight ? '100vh' : 200,
      }}
      role="status"
      aria-label={messages.common.loading}
    >
      <CircularProgress />
    </Box>
  )
}
