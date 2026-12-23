import { useState, type MouseEvent } from 'react'
import {
  AppBar,
  Avatar,
  Box,
  Container,
  IconButton,
  ListItem,
  ListItemText,
  Menu,
  MenuItem,
  Toolbar,
  Typography,
} from '@mui/material'
import Logout from '@mui/icons-material/Logout'
import Person from '@mui/icons-material/Person'
import { Link as RouterLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/authContext'
import { messages } from '../messages'
import { fullName } from '../user'
import { DeadlinesMenu } from './DeadlinesMenu'

function UserMenu() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [anchor, setAnchor] = useState<HTMLElement | null>(null)

  function openMenu(event: MouseEvent<HTMLElement>) {
    setAnchor(event.currentTarget)
  }

  function closeMenu() {
    setAnchor(null)
  }

  function openProfile() {
    closeMenu()
    navigate('/profile')
  }

  async function handleLogout() {
    closeMenu()
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <>
      <IconButton
        id="user-menu-button"
        onClick={openMenu}
        color="inherit"
        edge="end"
        aria-label={messages.auth.accountMenu}
        aria-haspopup="menu"
      >
        <Avatar sx={{ width: 34, height: 34, bgcolor: 'secondary.main' }}>
          {user && fullName(user).slice(0, 1).toUpperCase()}
        </Avatar>
      </IconButton>
      <Menu
        anchorEl={anchor}
        open={anchor !== null}
        onClose={closeMenu}
        aria-labelledby="user-menu-button"
      >
        <ListItem sx={{ pt: 1.5, pb: 0 }}>
          <ListItemText
            primary={user && fullName(user)}
            secondary={[user?.position, user?.email].filter(Boolean).join(' · ') || undefined}
          />
        </ListItem>
        <MenuItem onClick={openProfile}>
          <Person fontSize="small" sx={{ mr: 1.5 }} />
          {messages.auth.profile}
        </MenuItem>
        <MenuItem onClick={() => void handleLogout()}>
          <Logout fontSize="small" sx={{ mr: 1.5 }} />
          {messages.auth.logout}
        </MenuItem>
      </Menu>
    </>
  )
}

// The frame around every signed-in page: a top bar and the page content.
export function AppShell() {
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', minHeight: '100vh' }}>
      <AppBar position="static">
        <Toolbar>
          <Typography
            component={RouterLink}
            to="/"
            variant="h6"
            noWrap
            sx={{ color: 'inherit', textDecoration: 'none', flexGrow: 1 }}
          >
            {messages.app.title}
          </Typography>
          <DeadlinesMenu />
          <UserMenu />
        </Toolbar>
      </AppBar>
      <Container component="main" maxWidth="lg" sx={{ py: 4, flexGrow: 1 }}>
        <Outlet />
      </Container>
    </Box>
  )
}
