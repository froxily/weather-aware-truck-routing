/** Dates come from the API in UTC and are always shown in the local time of a place. */

export function clockTime(iso: string | Date, timezone: string): string {
  return format(iso, timezone, { hour: 'numeric', minute: '2-digit' })
}

export function weekdayAndTime(iso: string | Date, timezone: string): string {
  return format(iso, timezone, {
    weekday: 'short',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  })
}

export function dayAndTime(iso: string | Date, timezone: string): string {
  return format(iso, timezone, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  })
}

export function shortDay(iso: string | Date, timezone: string): string {
  return format(iso, timezone, { weekday: 'short', month: 'short', day: 'numeric' })
}

export function timezoneName(timezone: string, at: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-US', { timeZone: timezone, timeZoneName: 'short' })
  return parts.formatToParts(at).find((part) => part.type === 'timeZoneName')?.value ?? timezone
}

export function duration(minutes: number): string {
  const hours = Math.floor(minutes / 60)
  const rest = Math.round(minutes % 60)
  if (hours === 0) return `${rest} min`
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`
}

export function miles(value: number): string {
  const digits = value > 0 && value < 10 ? 1 : 0
  return `${value.toLocaleString('en-US', { maximumFractionDigits: digits })} mi`
}

/** A Date as the text a datetime-local input needs, on the clock of a time zone. */
export function toInputValue(date: Date, timezone?: string): string {
  const text = new Intl.DateTimeFormat('sv-SE', {
    timeZone: timezone,
    dateStyle: 'short',
    timeStyle: 'short',
  }).format(date)
  return text.replace(' ', 'T')
}

/** The next full hour on the clock of a time zone, ready for a datetime-local input. */
export function nextFullHour(now: Date, timezone?: string): string {
  const inOneHour = new Date(now.getTime() + 3_600_000)
  return `${toInputValue(inOneHour, timezone).slice(0, -2)}00`
}

/** Building a formatter is slow and the slider needs one on every frame, so each is kept. */
const formatters = new Map<string, Intl.DateTimeFormat>()

function format(value: string | Date, timeZone: string, options: Intl.DateTimeFormatOptions) {
  const key = timeZone + JSON.stringify(options)
  let formatter = formatters.get(key)
  if (!formatter) {
    formatter = new Intl.DateTimeFormat('en-US', { ...options, timeZone })
    formatters.set(key, formatter)
  }
  return formatter.format(new Date(value))
}
