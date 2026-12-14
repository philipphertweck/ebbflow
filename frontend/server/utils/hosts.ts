// Hostname of a Host header or allow-list entry: lowercase, port stripped, IPv6 brackets kept.
function hostname(value: string): string {
  const v = value.trim().toLowerCase()
  if (v.startsWith('[')) return v.slice(0, v.indexOf(']') + 1)
  return v.split(':')[0] ?? ''
}

export function isAllowedHost(hostHeader: string | undefined, allowed: string): boolean {
  if (!hostHeader) return false
  const host = hostname(hostHeader)
  return host !== '' && allowed.split(',').map(hostname).includes(host)
}
