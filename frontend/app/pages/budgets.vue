<script setup lang="ts">
const { t, locale } = useI18n()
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
function goalState(g: GoalOut) {
  if (g.state !== 'open') return t(`goals.state.${g.state}`)
  return g.per_month === null ? '' : t('goals.perMonth', { amount: goalMoney(g, g.per_month) })
}
</script>

<template>
  <UContainer class="py-10">
    <h1 class="mb-6 text-3xl font-bold">{{ t('budgets.title') }}</h1>

    <section class="mb-10 space-y-4">
      <UAlert v-if="budgetsError" color="error" :title="t('budgets.failed')" />
      <template v-else-if="budgets">
        <p v-if="budgets.other_currencies.length" class="text-sm text-muted">
          {{ t('overview.otherCurrencies', { currency, others: budgets.other_currencies.join(', ') }) }}
        </p>
        <MonthSwitch v-if="month" :months="list" :index="index" @select="select" />
        <p class="text-sm text-muted">{{ t('budgets.everyMonth') }}</p>
        <UButton :disabled="!free.length" @click="budgetOpen = null">{{ t('budgets.add') }}</UButton>
        <p v-if="!rows.length" class="text-muted">{{ t('budgets.empty') }}</p>
        <template v-else>
          <div class="rounded-lg border border-default p-4" data-testid="budget-sum">
            <BudgetRow
              :name="t('budgets.total')"
              :amount="budgets.amount"
              :spent="budgets.spent"
              :remaining="budgets.remaining"
              :currency="currency"
            />
          </div>
          <ul class="divide-y divide-default">
            <li v-for="row in rows" :key="row.category_id" class="py-3" :data-testid="`budget-${row.category_id}`">
              <BudgetRow
                :name="row.name"
                :amount="row.amount"
                :spent="row.spent"
                :remaining="row.remaining"
                :currency="currency"
                :to="row.to"
              />
              <div class="flex justify-end gap-1">
                <UButton
                  color="neutral"
                  variant="ghost"
                  :aria-label="`${t('budgets.edit')}: ${row.name}`"
                  @click="budgetOpen = row"
                >
                  {{ t('budgets.edit') }}
                </UButton>
                <UButton
                  color="error"
                  variant="ghost"
                  :aria-label="`${t('budgets.remove')}: ${row.name}`"
                  @click="remove(() => api.deleteBudget(row.category_id), refreshBudgets, t('budgets.removeFailed'))"
                >
                  {{ t('budgets.remove') }}
                </UButton>
              </div>
            </li>
          </ul>
        </template>
      </template>
    </section>

    <section class="space-y-4">
      <h2 class="text-xl font-semibold">{{ t('goals.title') }}</h2>
      <UAlert v-if="goalsError" color="error" :title="t('goals.failed')" />
      <template v-else>
        <UButton @click="goalOpen = null">{{ t('goals.add') }}</UButton>
        <p v-if="!goals.length" class="text-muted">{{ t('goals.empty') }}</p>
        <ul class="divide-y divide-default">
          <li v-for="g in goals" :key="g.id" class="space-y-1 py-3" :data-testid="`goal-${g.id}`">
            <div class="flex flex-wrap items-baseline justify-between gap-x-3">
              <h3 class="min-w-0 break-words font-semibold">{{ g.name }}</h3>
              <span class="text-sm tabular-nums" :class="g.state === 'overdue' ? 'font-semibold text-error' : 'text-muted'">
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
            <p class="text-sm text-muted tabular-nums">{{ goalProgress(g) }}</p>
            <p v-if="g.target_date || g.account_name" class="text-sm text-muted break-words">
              <span v-if="g.target_date">{{ t('goals.until', { date: formatBalanceDate(g.target_date, locale) }) }}</span>
              <span v-if="g.target_date && g.account_name"> · </span>
              <span v-if="g.account_name">{{ t('goals.account', { name: g.account_name }) }}</span>
            </p>
            <div class="flex justify-end gap-1">
              <UButton color="neutral" variant="ghost" :aria-label="`${t('budgets.edit')}: ${g.name}`" @click="goalOpen = g">
                {{ t('budgets.edit') }}
              </UButton>
              <UButton color="error" variant="ghost" :aria-label="`${t('goals.delete')}: ${g.name}`" @click="deleting = g">
                {{ t('goals.delete') }}
              </UButton>
            </div>
          </li>
        </ul>
      </template>
    </section>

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
  </UContainer>
</template>
