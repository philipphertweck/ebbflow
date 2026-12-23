<script setup lang="ts">
const { t, locale } = useI18n()
const route = useRoute()

const { health } = await useHealth()
const { data: accounts, error: accountsError } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })
const { data: categories } = await useFetch<CategoryOut[]>('/api/categories', { default: () => [] })
const { data: balances, error: balancesError } = await useFetch<BalancesOut>('/api/overview/balances', {
  query: { days: 365 }
})
const { data: months, error: monthsError } = await useFetch<OverviewMonthsOut>('/api/overview/months', {
  query: { months: 12 }
})

const list = computed(() => months.value?.months ?? [])
const { index, month, select } = useMonth(list)

const { data: totals, error: totalsError } = await useFetch<OverviewCategoriesOut>('/api/overview/categories', {
  query: computed(() => (month.value ? { month: month.value.month } : {}))
})

// An extra: the overview works without it.
const { data: forecast } = await useFetch<ForecastOut>('/api/forecast')
const monthEnd = computed(() => forecast.value && hasCoveredBalance(accounts.value, forecast.value.currency)
  ? { balance: forecast.value.month_ends[0]!.balance, currency: forecast.value.currency }
  : null)

// An extra as well: a failure only hides the block.
const { data: budgets } = await useFetch<BudgetsOut>('/api/budgets', {
  query: computed(() => (month.value ? { month: month.value.month } : {}))
})

const failed = computed(() =>
  accountsError.value || balancesError.value || monthsError.value || totalsError.value)
const problem = computed(() => {
  if (health.value?.status !== 'ok') return healthLabel(t, health.value ?? null)
  return failed.value ? { tone: 'error' as const, text: t('overview.failed') } : null
})

const PERIODS = [{ days: 92, label: 'overview.months3' }, { days: 365, label: 'overview.months12' }]
const days = ref(365)
const points = computed(() => balances.value?.points.slice(-days.value) ?? [])
const estimatedUntil = computed(() => {
  const complete = balances.value?.complete_from
  return complete && points.value[0] && complete > points.value[0].date ? complete : null
})

const currency = computed(() => months.value?.currency ?? 'EUR')
const money = (amount: string) => formatMoney(amount, currency.value, locale.value)
const tiles = computed(() => month.value
  ? [
      { key: 'income', value: month.value.income, mark: 'bg-(--chart-income)' },
      { key: 'expenses', value: month.value.expenses, mark: 'bg-(--chart-expenses)' },
      { key: 'net', value: month.value.net, mark: null }
    ]
  : [])

const names = computed(() => new Map(categories.value.map(c => [c.id, categoryName(t, c)])))
function sideItems(side: 'income' | 'expense') {
  if (!month.value) return []
  const range = monthRange(month.value.month)
  return (totals.value?.items ?? []).filter(i => i.side === side).map((i) => {
    const key = String(i.category_id ?? 'none')
    return {
      key,
      name: (i.category_id !== null && names.value.get(i.category_id)) || t('transactions.uncategorized'),
      total: i.total,
      to: { path: '/transactions', query: { category: key, ...range } }
    }
  })
}
const closest = computed(() => closestBudgets(budgets.value?.items ?? []).map(item => ({
  ...item,
  name: names.value.get(item.category_id) ?? '',
  to: { path: '/transactions', query: { category: String(item.category_id), ...monthRange(budgets.value!.month) } }
})))
const expenses = computed(() => sideItems('expense'))
const income = computed(() => sideItems('income'))
</script>

<template>
  <UContainer class="py-10">
    <h1 class="mb-6 text-3xl font-bold">{{ t('overview.title') }}</h1>
    <UAlert v-if="problem" :color="problem.tone" :title="problem.text" />
    <p v-else-if="!accounts.length" class="text-muted">
      {{ t('overview.noAccounts') }}
      <NuxtLink to="/connections" class="text-primary underline">{{ t('overview.toConnections') }}</NuxtLink>
    </p>
    <div v-else class="space-y-4">
      <p v-if="months?.other_currencies.length" class="text-sm text-muted">
        {{ t('overview.otherCurrencies', { currency, others: months.other_currencies.join(', ') }) }}
      </p>

      <section class="rounded-lg border border-default p-4">
        <div class="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 class="text-sm text-muted">{{ t('overview.balance') }}</h2>
            <p class="text-3xl font-semibold" data-testid="balance-total">
              {{ balances?.complete_from && points.length ? money(points.at(-1)!.balance) : '–' }}
            </p>
            <NuxtLink v-if="monthEnd" to="/forecast" class="mt-1 block text-sm hover:underline" data-testid="month-end-forecast">
              {{ t('overview.monthEnd') }}
              <span class="font-semibold tabular-nums">{{ formatMoney(monthEnd.balance, monthEnd.currency, locale) }}</span>
              <span class="block text-muted">{{ t('overview.monthEndScope') }}</span>
            </NuxtLink>
          </div>
          <div v-if="balances?.complete_from" class="flex gap-1">
            <UButton
              v-for="p in PERIODS"
              :key="p.days"
              size="sm"
              color="neutral"
              :variant="days === p.days ? 'solid' : 'outline'"
              :aria-pressed="days === p.days"
              @click="days = p.days"
            >
              {{ t(p.label) }}
            </UButton>
          </div>
        </div>
        <template v-if="balances?.complete_from">
          <BalanceChart :points="points" :currency="currency" :label="t('overview.balanceChart')" />
          <p v-if="estimatedUntil" class="mt-2 text-xs text-muted">
            {{ t('overview.estimated', { date: formatBalanceDate(estimatedUntil, locale) }) }}
          </p>
        </template>
        <p v-else class="text-muted">{{ t('overview.noBalance') }}</p>
      </section>

      <template v-if="month">
        <MonthSwitch class="pt-4" :months="list" :index="index" @select="select" />

        <dl class="grid gap-3 sm:grid-cols-3">
          <div v-for="tile in tiles" :key="tile.key" class="rounded-lg border border-default p-4">
            <dt class="flex items-center gap-1.5 text-sm text-muted">
              <span v-if="tile.mark" class="size-2.5 rounded-sm" :class="tile.mark" />{{ t(`overview.${tile.key}`) }}
            </dt>
            <dd class="text-2xl font-semibold" :data-testid="`tile-${tile.key}`">{{ money(tile.value) }}</dd>
          </div>
        </dl>

        <section v-if="budgets?.items.length" class="space-y-3 rounded-lg border border-default p-4" data-testid="budget-block">
          <div class="flex flex-wrap items-baseline justify-between gap-2">
            <h2 class="font-semibold">{{ t('budgets.title') }}</h2>
            <NuxtLink
              :to="{ path: '/budgets', query: route.query.month ? { month: month.month } : {} }"
              class="text-sm text-primary underline"
            >
              {{ t('budgets.all') }}
            </NuxtLink>
          </div>
          <BudgetRow
            :name="t('budgets.total')"
            :amount="budgets.amount"
            :spent="budgets.spent"
            :remaining="budgets.remaining"
            :currency="budgets.currency"
          />
          <ul class="space-y-3 border-t border-default pt-3">
            <li v-for="row in closest" :key="row.category_id">
              <BudgetRow
                :name="row.name"
                :amount="row.amount"
                :spent="row.spent"
                :remaining="row.remaining"
                :currency="budgets.currency"
                :to="row.to"
              />
            </li>
          </ul>
        </section>

        <section class="rounded-lg border border-default p-4">
          <MonthBars :months="list" :currency="currency" :selected="month.month" @select="select" />
        </section>

        <section class="rounded-lg border border-default p-4">
          <h2 class="mb-2 font-semibold">{{ t('overview.expensesByCategory') }}</h2>
          <CategoryBars v-if="expenses.length" :items="expenses" :currency="currency" side="expense" />
          <p v-else class="text-sm text-muted">{{ t('overview.noExpenses') }}</p>
          <template v-if="income.length">
            <h3 class="mt-6 mb-2 text-sm font-semibold text-muted">{{ t('overview.incomeByCategory') }}</h3>
            <CategoryBars :items="income" :currency="currency" side="income" />
          </template>
        </section>
      </template>
    </div>
  </UContainer>
</template>
