<script setup lang="ts">
const { t, locale } = useI18n()
useHead({ title: () => t('budgets.title') })
const api = useApi()
const toast = useToast()

const { data: categories } = await useFetch<CategoryOut[]>('/api/categories', { default: () => [] })
const { data: accounts } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })
const { data: months } = await useFetch<OverviewMonthsOut>('/api/overview/months', { query: { months: 12 } })
const list = computed(() => months.value?.months ?? [])
const { index, month, select } = useMonth(list)
const { data: budgets, error: budgetsError, refresh: refreshBudgets } = await useFetch<BudgetsOut>('/api/budgets', {
  query: computed(() => (month.value ? { month: month.value.month } : {}))
})
const { data: goals, error: goalsError, refresh: refreshGoals } = await useFetch<GoalOut[]>('/api/goals', {
  default: () => []
})

const currency = computed(() => budgets.value?.currency ?? 'EUR')
const rows = computed(() => {
  if (!budgets.value) return []
  const names = new Map(categories.value.map(c => [c.id, categoryName(t, c)]))
  const range = monthRange(budgets.value.month)
  return budgets.value.items
    .map(item => ({
      ...item,
      name: names.get(item.category_id) ?? '',
      category: categories.value.find(c => c.id === item.category_id),
      to: { path: '/transactions', query: { category: String(item.category_id), ...range } }
    }))
    .sort((a, b) => a.name.localeCompare(b.name, intlLocale(locale.value)))
})
const free = computed(() => {
  const taken = new Set(budgets.value?.items.map(i => i.category_id))
  return categories.value.filter(c => c.kind === 'expense' && !taken.has(c.id))
})

// undefined: closed; null: a new one
const budgetOpen = ref<BudgetStatusOut | null>()
const goalOpen = ref<GoalOut | null>()
const deleting = ref<GoalOut | null>(null)
const busy = ref(false)
const dialogCategories = computed(() => budgetOpen.value
  ? categories.value.filter(c => c.id === budgetOpen.value!.category_id)
  : free.value)

async function budgetSaved() {
  budgetOpen.value = undefined
  await refreshBudgets()
}

async function goalSaved() {
  goalOpen.value = undefined
  await refreshGoals()
}

// Reloads also after a failure: the entry may have been removed elsewhere.
async function remove(action: () => Promise<unknown>, reload: () => Promise<void>, failed: string) {
  if (busy.value) return
  busy.value = true
  try {
    await action()
  } catch {
    toast.add({ title: failed, color: 'error' })
  }
  await reload()
  busy.value = false
}

async function confirmDelete() {
  const id = deleting.value!.id
  await remove(() => api.deleteGoal(id), refreshGoals, t('goals.deleteFailed'))
  deleting.value = null
}

const goalMoney = (g: GoalOut, amount: string) => formatMoney(amount, g.currency, locale.value)
function goalProgress(g: GoalOut) {
  return g.saved === null
    ? t('goals.targetOnly', { target: goalMoney(g, g.target) })
    : t('goals.savedOf', { saved: goalMoney(g, g.saved), target: goalMoney(g, g.target) })
}
const sums = computed(() => {
  const b = budgets.value!
  const money = (amount: string) => formatMoney(amount, currency.value, locale.value)
  const over = isOver(b)
  return [
    { key: 'budget', title: t('budgets.sumBudget'), value: money(b.amount), tone: 'sky', icon: 'i-lucide-target' },
    { key: 'spent', title: t('budgets.sumSpent'), value: money(b.spent), tone: 'orange', icon: 'i-lucide-list' },
    {
      key: 'rest',
      title: t(over ? 'budgets.sumOver' : 'budgets.sumLeft'),
      value: money(over ? b.remaining.slice(1) : b.remaining),
      tone: over ? 'peach' as const : 'green' as const,
      icon: over ? 'i-lucide-triangle-alert' : 'i-lucide-wallet'
    }
  ] as const
})
const budgetMenu = (row: BudgetStatusOut) => [
  { label: t('budgets.edit'), icon: 'i-lucide-pencil', onSelect: () => (budgetOpen.value = row) },
  {
    label: t('budgets.remove'),
    icon: 'i-lucide-trash-2',
    color: 'error' as const,
    onSelect: () => remove(() => api.deleteBudget(row.category_id), refreshBudgets, t('budgets.removeFailed'))
  }
]
const goalMenu = (g: GoalOut) => [
  { label: t('budgets.edit'), icon: 'i-lucide-pencil', onSelect: () => (goalOpen.value = g) },
  { label: t('goals.delete'), icon: 'i-lucide-trash-2', color: 'error' as const, onSelect: () => (deleting.value = g) }
]
function goalState(g: GoalOut) {
  if (g.state !== 'open') return t(`goals.state.${g.state}`)
  return g.per_month === null ? '' : t('goals.perMonth', { amount: goalMoney(g, g.per_month) })
}
</script>

<template>
  <div>
    <PageHeader :title="t('nav.budgets')">
      <MonthSwitch v-if="budgets && month" class="max-sm:w-full sm:ml-4" :months="list" :index="index" @select="select" />
    </PageHeader>

    <div class="space-y-2.5 sm:space-y-4">
      <p v-if="budgets?.other_currencies.length" class="text-sm text-muted">
        {{ t('overview.otherCurrencies', { currency, others: budgets.other_currencies.join(', ') }) }}
      </p>
      <div v-if="rows.length" class="grid grid-cols-2 gap-2.5 sm:grid-cols-3 sm:gap-4" data-testid="budget-sum">
        <Tile
          v-for="(sum, i) in sums"
          :key="sum.key"
          :title="sum.title"
          :value="sum.value"
          :tone="sum.tone"
          :icon="sum.icon"
          :class="{ 'max-sm:col-span-2': i === 2 }"
        />
      </div>

      <div class="grid items-start gap-2.5 sm:gap-4 xl:grid-cols-[3fr_2fr]">
        <Block :title="t('budgets.title')">
          <template v-if="rows.length" #actions>
            <UButton color="neutral" variant="outline" icon="i-lucide-plus" class="bg-page hover:bg-line disabled:bg-page aria-disabled:bg-page" :disabled="!free.length" @click="budgetOpen = null">
              {{ t('budgets.add') }}
            </UButton>
          </template>
          <UAlert v-if="budgetsError" color="error" :title="t('budgets.failed')" />
          <template v-else-if="budgets">
            <p class="text-muted">{{ t(rows.length ? 'budgets.everyMonth' : 'budgets.empty') }}</p>
            <UButton v-if="!rows.length" icon="i-lucide-plus" class="mt-2.5" :disabled="!free.length" @click="budgetOpen = null">
              {{ t('budgets.add') }}
            </UButton>
            <ul v-if="rows.length" class="mt-2 divide-y divide-line">
              <li v-for="row in rows" :key="row.category_id" class="flex items-center gap-1 py-3" :data-testid="`budget-${row.category_id}`">
                <BudgetRow
                  class="min-w-0 flex-1"
                  :name="row.name"
                  :category="row.category"
                  :amount="row.amount"
                  :spent="row.spent"
                  :remaining="row.remaining"
                  :currency="currency"
                  :to="row.to"
                />
                <RowMenu class="-mr-2" :label="t('budgets.actions', { name: row.name })" :items="budgetMenu(row)" />
              </li>
            </ul>
          </template>
        </Block>

        <Block :title="t('goals.title')">
          <template v-if="!goalsError && goals.length" #actions>
            <UButton color="neutral" variant="outline" icon="i-lucide-plus" class="bg-page hover:bg-line disabled:bg-page aria-disabled:bg-page" @click="goalOpen = null">
              {{ t('goals.add') }}
            </UButton>
          </template>
          <UAlert v-if="goalsError" color="error" :title="t('goals.failed')" />
          <template v-else>
            <template v-if="!goals.length">
              <p class="text-muted">{{ t('goals.empty') }}</p>
              <UButton icon="i-lucide-plus" class="mt-2.5" @click="goalOpen = null">{{ t('goals.add') }}</UButton>
            </template>
            <ul v-if="goals.length" class="mt-2 divide-y divide-line">
              <li v-for="g in goals" :key="g.id" class="flex items-center gap-1 py-3" :data-testid="`goal-${g.id}`">
                <div class="min-w-0 flex-1 space-y-1">
                  <div class="flex flex-wrap items-baseline justify-between gap-x-3">
                    <h3 class="min-w-0 break-words font-semibold">{{ g.name }}</h3>
                    <span class="text-sm" :class="g.state === 'overdue' ? 'font-semibold text-error' : 'text-muted'">
                      {{ goalState(g) }}
                    </span>
                  </div>
                  <ProgressBar
                    v-if="g.percent !== null"
                    :percent="g.percent"
                    :label="g.name"
                    :value-text="`${goalProgress(g)}, ${goalState(g)}`"
                    bar-class="bg-(--chart-income)"
                  />
                  <p class="text-sm text-muted">{{ goalProgress(g) }}</p>
                  <p v-if="g.target_date || g.account_name" class="text-sm text-muted break-words">
                    <span v-if="g.target_date">{{ t('goals.until', { date: formatBalanceDate(g.target_date, locale) }) }}</span>
                    <span v-if="g.target_date && g.account_name"> · </span>
                    <span v-if="g.account_name">{{ t('goals.account', { name: g.account_name }) }}</span>
                  </p>
                </div>
                <RowMenu class="-mr-2" :label="t('goals.actions', { name: g.name })" :items="goalMenu(g)" />
              </li>
            </ul>
          </template>
        </Block>
      </div>
    </div>

    <BudgetDialog
      v-if="budgetOpen !== undefined"
      :budget="budgetOpen"
      :categories="dialogCategories"
      @close="budgetOpen = undefined"
      @saved="budgetSaved"
    />
    <GoalDialog
      v-if="goalOpen !== undefined"
      :goal="goalOpen"
      :accounts="accounts"
      @close="goalOpen = undefined"
      @saved="goalSaved"
    />
    <UModal v-if="deleting" :open="true" :title="t('goals.deleteTitle')" @update:open="deleting = null">
      <template #body>
        <p class="mb-4">{{ t('goals.deleteText', { name: deleting.name }) }}</p>
        <div class="flex justify-end gap-2">
          <UButton color="neutral" variant="outline" @click="deleting = null">{{ t('categories.cancel') }}</UButton>
          <UButton color="error" :loading="busy" @click="confirmDelete">{{ t('goals.delete') }}</UButton>
        </div>
      </template>
    </UModal>
  </div>
</template>
