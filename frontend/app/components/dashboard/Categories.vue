<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

// The largest ones are in sight; the rest and the income are one click away.
const SHOWN = 8
const props = defineProps<BlockProps>()
const { t, locale } = useI18n()
const { data: categories, error: categoriesError } = useDashCategories()
const { data: totals, error: totalsError } = useFetch<OverviewCategoriesOut>('/api/overview/categories', {
  key: computed(() => `dash-totals-${props.month ?? ''}`),
  query: computed(() => (props.month ? { month: props.month } : {}))
})

const byId = computed(() => new Map(categories.value.map(c => [c.id, c])))
function sideItems(side: 'income' | 'expense') {
  if (!props.month) return []
  const range = monthRange(props.month)
  return (totals.value?.items ?? []).filter(i => i.side === side).map((i) => {
    const key = String(i.category_id ?? 'none')
    const category = i.category_id === null ? null : byId.value.get(i.category_id) ?? null
    return {
      key,
      name: category ? categoryName(t, category) : t('transactions.uncategorized'),
      color: categoryColor(category),
      total: i.total,
      to: { path: '/transactions', query: { category: key, ...range } }
    }
  })
}
const expenses = computed(() => sideItems('expense'))
const income = computed(() => sideItems('income'))
const total = computed(() => formatMoney(sumMoney(expenses.value.map(i => i.total)), props.currency, locale.value))
const failed = computed(() => !!(totalsError.value || categoriesError.value))
const more = computed(() => expenses.value.length > SHOWN || income.value.length > 0)
</script>

<template>
  <Block v-if="!failed && (expenses.length || income.length)" :title="t('dashboard.block.categories')">
    <template v-if="expenses.length">
      <p class="mb-2 text-[21px] font-bold" data-testid="categories-total">{{ total }}</p>
      <CategoryBars :items="expenses.slice(0, SHOWN)" :currency="currency" side="expense" />
    </template>
    <p v-else class="text-muted">{{ t('overview.noExpenses') }}</p>
    <details v-if="more">
      <summary class="flex min-h-11 cursor-pointer items-center gap-2 font-bold text-link">
        {{ income.length ? t('dashboard.moreAndIncome') : t('dashboard.moreCategories') }}
      </summary>
      <CategoryBars v-if="expenses.length > SHOWN" :items="expenses.slice(SHOWN)" :currency="currency" side="expense" />
      <template v-if="income.length">
        <h3 class="mt-3 mb-1 font-semibold">{{ t('overview.incomeByCategory') }}</h3>
        <CategoryBars :items="income" :currency="currency" side="income" />
      </template>
    </details>
  </Block>
  <DashboardEmpty
    v-else
    :title="t('dashboard.block.categories')"
    :failed="failed"
    :text="totals || !month ? t('overview.noExpenses') : undefined"
    :link="totals || !month ? { to: '/transactions', text: t('dashboard.toTransactions') } : undefined"
  />
</template>
