// The Transactions filters as they live in the URL. "" means "not set".
export interface TransactionFilters {
  account: string
  category: string // a category id or "none" (uncategorized)
  q: string
  from: string
  to: string
  tag: string
}

export const NO_FILTERS: TransactionFilters = { account: '', category: '', q: '', from: '', to: '', tag: '' }

// Nine digits: larger numbers would overflow the backend's integer ids.
const isId = (v: string) => /^[1-9]\d{0,8}$/.test(v)

export function isDate(v: string): boolean {
  if (!/^[1-9]\d{3}-\d{2}-\d{2}$/.test(v)) return false
  const d = new Date(`${v}T00:00:00Z`)
  return !Number.isNaN(d.getTime()) && d.toISOString().startsWith(v)
}

// Anything invalid (also repeated parameters) counts as not set.
export function parseFilters(query: Record<string, unknown>): TransactionFilters {
  const get = (key: string, valid: (v: string) => boolean) => {
    const v = query[key]
    return typeof v === 'string' && valid(v) ? v : ''
  }
  return {
    account: get('account', isId),
    category: get('category', v => v === 'none' || isId(v)),
    q: get('q', v => v.length <= 100),
    from: get('from', isDate),
    to: get('to', isDate),
    tag: get('tag', v => v.length <= 50)
  }
}

export function filterQuery(filters: TransactionFilters): Record<string, string> {
  return Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== ''))
}

// The set filters that are shown as removable chips; the search term stays visible in its field.
export function activeFilters(filters: TransactionFilters) {
  return (['account', 'category', 'tag', 'from', 'to'] as const).filter(key => filters[key] !== '')
}

export function apiQuery(f: TransactionFilters) {
  return {
    ...(f.account && { account_id: f.account }),
    ...(f.category && (f.category === 'none' ? { uncategorized: true } : { category_id: f.category })),
    ...(f.q.trim() && { q: f.q.trim() }),
    ...(f.from && { date_from: f.from }),
    ...(f.to && { date_to: f.to }),
    ...(f.tag && { tag: f.tag })
  }
}
