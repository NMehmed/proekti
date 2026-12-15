import { Box, Typography } from '@mui/material'
import type { ReactNode } from 'react'

interface AuthLayoutProps {
  title: string
  children: ReactNode
  footer: ReactNode
}

// A centred card for the sign-in and the sign-up forms.
export function AuthLayout({ title, children, footer }: AuthLayoutProps) {
  return (
    <Box
      sx={{
        minHeight: '100vh',
        display: 'grid',
        placeItems: 'center',
        p: 2,
      }}
    >
      <Box sx={{ width: '100%', maxWidth: 420 }}>
        <Typography
          variant="h4"
          component="h1"
          sx={{ mb: 3, textAlign: 'center' }}
        >
          {title}
        </Typography>
        <Box
          sx={{
            p: { xs: 3, sm: 4 },
            bgcolor: 'background.paper',
            borderRadius: 2,
            boxShadow: 1,
          }}
        >
          {children}
          <Box sx={{ mt: 3, textAlign: 'center' }}>{footer}</Box>
        </Box>
      </Box>
    </Box>
  )
}
