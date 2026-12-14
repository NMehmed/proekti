import { Box, Button, Typography } from '@mui/material'
import { Link as RouterLink } from 'react-router-dom'
import { messages } from '../messages'

export function NotFoundPage() {
  return (
    <Box
      sx={{
        minHeight: '100vh',
        display: 'grid',
        placeItems: 'center',
        p: 2,
        textAlign: 'center',
      }}
    >
      <Box>
        <Typography variant="h3" component="h1" gutterBottom>
          404
        </Typography>
        <Typography color="text.secondary" sx={{ mb: 3 }}>
          {messages.notFound.title}
        </Typography>
        <Button variant="contained" component={RouterLink} to="/">
          {messages.notFound.home}
        </Button>
      </Box>
    </Box>
  )
}
