import { useState } from 'react'
import {
  Alert,
  Box,
  Button,
  Card,
  CardActionArea,
  CardContent,
  Stack,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from '@mui/material'
import Add from '@mui/icons-material/Add'
import { Link as RouterLink, useNavigate, useSearchParams } from 'react-router-dom'
import * as api from '../api/endpoints'
import type { ProjectStatus, ProjectWithRole } from '../api/types'
import { useLoad } from '../api/useLoad'
import { useAuth } from '../auth/authContext'
import { ProjectCreateDialog } from '../components/ProjectCreateDialog'
import { RoleChip } from '../components/RoleChip'
import { PageLoader } from '../components/PageLoader'
import { ProjectProgress } from '../components/ProjectProgress'
import { ProjectStatusChips } from '../components/ProjectStatusChips'
import { formatDay } from '../format'
import { fill, messages } from '../messages'
import { fullName, nameWithUsername } from '../user'

// "all" shows everything and "overdue" cuts across the three statuses.
type ProjectFilter = 'all' | ProjectStatus | 'overdue'

// In the order the filters are offered.
const projectFilters: ProjectFilter[] = ['all', 'active', 'finished', 'paused', 'overdue']

const filterLabels: Record<ProjectFilter, string> = messages.projects.filters

// The chosen filter lives in the address (?filter=overdue), so it survives a visit
// to a project, and a link can open the list already filtered.
function filterInAddress(params: URLSearchParams): ProjectFilter {
  const chosen = params.get('filter') as ProjectFilter | null
  return chosen !== null && projectFilters.includes(chosen) ? chosen : 'all'
}

function matchesFilter(project: ProjectWithRole, filter: ProjectFilter): boolean {
  if (filter === 'all') return true
  if (filter === 'overdue') return project.is_overdue
  return project.status === filter
}

export function ProjectsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [creating, setCreating] = useState(false)
  const filter = filterInAddress(params)

  const { data: projects, error, reload } = useLoad(api.listProjects, 'projects')
  const shown = projects?.filter((project) => matchesFilter(project, filter))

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
              {fill(messages.projects.greeting, { name: fullName(user) })}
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

      {projects && projects.length > 0 && (
        <>
          <ToggleButtonGroup
            exclusive
            size="small"
            value={filter}
            onChange={(_event, chosen: ProjectFilter | null) => {
              // Clicking the chosen filter again clears the choice, so it is kept.
              if (chosen !== null) {
                setParams(
                  (previous) => {
                    // The default filter leaves the address clean.
                    if (chosen === 'all') previous.delete('filter')
                    else previous.set('filter', chosen)
                    return previous
                  },
                  { replace: true },
                )
              }
            }}
            aria-label={messages.projects.filterLabel}
            sx={{ flexWrap: 'wrap' }}
          >
            {projectFilters.map((option) => (
              <ToggleButton key={option} value={option}>
                {filterLabels[option]}
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
          {shown?.length === 0 && (
            <Alert severity="info">{messages.projects.noneInFilter}</Alert>
          )}
        </>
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
        {shown?.map((project) => (
          <Card key={project.id}>
            <CardActionArea
              component={RouterLink}
              to={`/projects/${project.id}`}
              sx={{ height: '100%' }}
            >
              <CardContent>
                <Stack spacing={1.5} sx={{ minHeight: 244 }}>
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
                      ? fill(messages.projects.lead, {
                          name: nameWithUsername(project.lead),
                        })
                      : messages.projects.noLead}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    {fill(messages.projects.lastActivity, {
                      date: formatDay(project.last_activity_at),
                    })}
                  </Typography>
                  <Stack
                    direction="row"
                    spacing={1}
                    sx={{ alignItems: 'center', flexWrap: 'wrap', rowGap: 0.5 }}
                  >
                    {project.role !== null && <RoleChip role={project.role} />}
                    <Typography variant="caption" color="text.secondary">
                      {fill(messages.projects.createdOn, {
                        date: formatDay(project.created_at),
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
