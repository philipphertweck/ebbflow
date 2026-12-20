export type AppLocale = 'de' | 'en'
export type Translate = (key: string, named?: Record<string, unknown>) => string

export function intlLocale(locale: string): 'de-DE' | 'en-GB' {
  return locale === 'en' ? 'en-GB' : 'de-DE'
}
