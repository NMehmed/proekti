const dateFormat = new Intl.DateTimeFormat('bg-BG', { dateStyle: 'medium' })
const momentFormat = new Intl.DateTimeFormat('bg-BG', {
  dateStyle: 'medium',
  timeStyle: 'short',
})

// The day of a moment, without its time.
export function formatDay(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : dateFormat.format(date)
}

// A moment with its time of day, for when something happened.
export function formatMoment(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : momentFormat.format(date)
}

// "2026-12-31" is a plain date, so it is read as local time to avoid a day shift.
export function formatDate(isoDate: string): string {
  const [year, month, day] = isoDate.split('-').map(Number)
  const date = new Date(year, month - 1, day)
  return Number.isNaN(date.getTime()) ? isoDate : dateFormat.format(date)
}
