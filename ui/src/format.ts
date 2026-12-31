export const size = (n: number) => n >= 1e12 ? (n / 1e12).toFixed(2) + ' TB' : n >= 1e9 ? (n / 1e9).toFixed(n >= 1e10 ? 0 : 1) + ' GB' : n >= 1e6 ? Math.round(n / 1e6) + ' MB' : n >= 1e3 ? Math.round(n / 1e3) + ' KB' : n + ' B'
export const gib = (n: number) => (n / 2 ** 30).toFixed(n >= 2 ** 30 * 9.95 ? 0 : 1)
export const clock = (n: number) => Math.floor(n / 60) + ':' + String(Math.floor(n % 60)).padStart(2, '0')
export function span(s: number | null | undefined) {
  if (s == null) return ''
  if (s < 60) return Math.max(1, Math.round(s)) + ' s'
  if (s < 3600) return Math.round(s / 60) + ' min'
  return Math.floor(s / 3600) + ' h ' + Math.round(s % 3600 / 60) + ' min'
}
export function when(at: number) {
  const d = new Date(at * 1000), now = new Date(), days = Math.round((new Date(now.toDateString()).getTime() - new Date(d.toDateString()).getTime()) / 864e5)
  const time = d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
  if (days === 0) return time
  if (days === 1) return 'Yesterday'
  if (days < 7) return d.toLocaleDateString('en-GB', { weekday: 'long' })
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', ...(d.getFullYear() !== now.getFullYear() ? { year: 'numeric' } : {}) })
}
export const plural = (n: number, one: string, many = one + 's') => n.toLocaleString('en-GB') + ' ' + (n === 1 ? one : many)
