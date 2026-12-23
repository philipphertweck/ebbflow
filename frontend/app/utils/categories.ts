import { intlLocale, type Translate } from '~/utils/i18n'
import type { components } from '~/types/api'

export type CategoryOut = components['schemas']['CategoryOut']
export type CategoryKind = components['schemas']['CategoryKind']
export type CategoryRuleOut = components['schemas']['CategoryRuleOut']

export type BalancesOut = components['schemas']['BalancesOut']
export type OverviewMonthsOut = components['schemas']['OverviewMonthsOut']
export type OverviewCategoriesOut = components['schemas']['OverviewCategoriesOut']

export const CATEGORY_KINDS: CategoryKind[] = ['expense', 'income', 'transfer']

export function categoryName(t: Translate, c: CategoryOut): string {
  return c.name ?? t(`category.${c.key}`)
}

export function sortCategories(t: Translate, categories: CategoryOut[], locale: string): CategoryOut[] {
  return [...categories].sort((a, b) =>
    CATEGORY_KINDS.indexOf(a.kind) - CATEGORY_KINDS.indexOf(b.kind)
    || categoryName(t, a).localeCompare(categoryName(t, b), intlLocale(locale))
  )
}

// Select items: the extra options first, then one labelled group per kind.
export function categoryItems(
  t: Translate,
  categories: CategoryOut[],
  locale: string,
  extra: { label: string, value: string }[] = []
) {
  const sorted = sortCategories(t, categories, locale)
  const groups = CATEGORY_KINDS.map((kind) => {
    const items = sorted.filter(c => c.kind === kind).map(c => ({ label: categoryName(t, c), value: String(c.id) }))
    return items.length ? [{ type: 'label' as const, label: t(`categoryKind.${kind}`) }, ...items] : []
  })
  return [extra, ...groups].filter(g => g.length)
}
