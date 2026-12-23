// Which of the eight hues (--cat-1..8 in main.css) a category wears.
export const CATEGORY_HUES: Record<string, number> = {
  housing: 1, utilities: 8, groceries: 2, dining: 7, household: 5, mobility: 4, travel: 8, shopping: 6,
  health: 7, insurance: 6, telecom: 4, entertainment: 3, education: 1, children: 7, gifts: 6, fees: 8,
  taxes: 5, cash: 2, other_expense: 8, salary: 1, benefits: 4, capital_income: 8, other_income: 2,
  transfer: 4, card_settlement: 6, savings: 2
}

// Own categories (no key) get theirs by id; null is "uncategorized".
export function categoryColor(category: { id: number, key?: string | null } | null): string {
  if (!category) return 'var(--cat-none)'
  return `var(--cat-${(category.key && CATEGORY_HUES[category.key]) || (category.id % 8) + 1})`
}
