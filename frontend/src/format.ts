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

const moneyFormat = new Intl.NumberFormat('bg-BG', {
  style: 'currency',
  currency: 'EUR',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

// A number of at most one decimal, as a person reads it.
const compactFormat = new Intl.NumberFormat('bg-BG', { maximumFractionDigits: 1 })

// A size in bytes, as a person reads it: "820 B", "12,5 KB", "3,2 MB".
export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  const units = ['KB', 'MB', 'GB']
  let size = bytes / 1024
  let unit = 0
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024
    unit += 1
  }
  return `${compactFormat.format(size)} ${units[unit]}`
}

// A sum in euro, as the API gives it ("12500.50"), said as a person reads it.
export function formatMoney(amount: string): string {
  return moneyFormat.format(Number(amount))
}

// What a person typed as a sum, in the form the API takes; null when it is no
// sum. A comma or a dot may separate the cents, and spaces mean nothing.
export function parseMoney(text: string): string | null {
  const typed = text.trim().replace(/\s+/g, '').replace(',', '.')
  if (!/^\d{1,10}(\.\d{1,2})?$/.test(typed)) return null
  const [euros, cents = ''] = typed.split('.')
  return `${euros}.${cents.padEnd(2, '0')}`
}
