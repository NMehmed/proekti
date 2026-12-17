import { useState } from 'react'
import {
  Alert,
  Box,
  Button,
  Card,
  CardActionArea,
  CardContent,
  Stack,
  Typography,
} from '@mui/material'
import Add from '@mui/icons-material/Add'
import { Link as RouterLink, useNavigate } from 'react-router-dom'
import * as api from '../api/endpoints'
import { useLoad } from '../api/useLoad'
import { useAuth } from '../auth/authContext'
import { ProjectCreateDialog } from '../components/ProjectCreateDialog'
import { RoleChip } from '../components/RoleChip'
import { PageLoader } from '../components/PageLoader'
import { ProjectProgress } from '../components/ProjectProgress'
import { ProjectStatusChips } from '../components/ProjectStatusChips'
import { formatDateTime } from '../format'
import { fill, messages } from '../messages'

export function ProjectsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [creating, setCreating] = useState(false)

  const { data: projects, error, reload } = useLoad(api.listProjects, 'projects')

  return (
    <Stack spacing={3}>
      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 2,
          flexWrap: 'wrap',
        }}
      >
        <Box>
          <Typography variant="h4" component="h1">
            {messages.projects.title}
          </Typography>
          {user && (
            <Typography color="text.secondary">
              {fill(messages.projects.greeting, { name: user.username })}
            </Typography>
          )}
        </Box>
        {user?.is_project_lead ? (
          <Button
            variant="contained"
            startIcon={<Add />}
            onClick={() => setCreating(true)}
          >
            {messages.projects.create}
          </Button>
        ) : (
          <Typography color="text.secondary">
            {messages.projects.leadsOnly}
          </Typography>
        )}
      </Box>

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
      {!projects && !error && <PageLoader />}
      {projects?.length === 0 && (
        <Alert severity="info">
          {user?.is_project_lead
            ? messages.projects.empty
            : messages.projects.noneYet}
        </Alert>
      )}

      <Box
        sx={{
          display: 'grid',
          gap: 3,
          gridTemplateColumns: {
            xs: '1fr',
            sm: 'repeat(2, 1fr)',
            md: 'repeat(3, 1fr)',
          },
        }}
      >
        {projects?.map((project) => (
          <Card key={project.id}>
            <CardActionArea
              component={RouterLink}
              to={`/projects/${project.id}`}
              sx={{ height: '100%' }}
            >
              <CardContent>
                <Stack spacing={1.5} sx={{ minHeight: 212 }}>
                  <Typography variant="h6" component="h2" noWrap>
                    {project.name}
                  </Typography>
                  <ProjectStatusChips
                    status={project.status}
                    isOverdue={project.is_overdue}
                  />
                  <Typography
                    color="text.secondary"
                    sx={{
                      flex: 1,
                      overflow: 'hidden',
                      display: '-webkit-box',
                      WebkitLineClamp: 2,
                      WebkitBoxOrient: 'vertical',
                    }}
                  >
                    {project.description}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    {project.lead
                      ? fill(messages.projects.lead, { name: project.lead.username })
                      : messages.projects.noLead}
                  </Typography>
                  <Stack
                    direction="row"
                    spacing={1}
                    sx={{ alignItems: 'center', flexWrap: 'wrap', rowGap: 0.5 }}
                  >
                    {project.role !== null && <RoleChip role={project.role} />}
                    <Typography variant="caption" color="text.secondary">
                      {fill(messages.projects.createdOn, {
                        date: formatDateTime(project.created_at),
                      })}
                    </Typography>
                  </Stack>
                  <ProjectProgress progress={project.progress} />
                </Stack>
              </CardContent>
            </CardActionArea>
          </Card>
        ))}
      </Box>

      <ProjectCreateDialog
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(project) => navigate(`/projects/${project.id}`)}
      />
    </Stack>
  )
}
