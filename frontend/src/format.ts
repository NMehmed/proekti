const dateFormat = new Intl.DateTimeFormat('bg-BG', { dateStyle: 'medium' })

export function formatDateTime(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : dateFormat.format(date)
}

// "2026-12-31" is a plain date, so it is read as local time to avoid a day shift.
export function formatDate(isoDate: string): string {
  const [year, month, day] = isoDate.split('-').map(Number)
  const date = new Date(year, month - 1, day)
  return Number.isNaN(date.getTime()) ? isoDate : dateFormat.format(date)
}
