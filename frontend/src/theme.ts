import { createTheme } from '@mui/material/styles'

export type ColorMode = 'light' | 'dark'

export function buildTheme(mode: ColorMode) {
  return createTheme({ palette: { mode } })
}
