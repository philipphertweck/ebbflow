<script setup lang="ts">
const { t, locale } = useI18n()
const api = useApi()
const toast = useToast()

const { health } = await useHealth()
const { data: accounts, error: accountsError } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })
const { data: categories } = await useFetch<CategoryOut[]>('/api/categories', { default: () => [] })
const { data: recurring, error: recurringError, refresh } = await useFetch<RecurringOut>('/api/recurring')
// Taken over from the server render, so that hydration agrees on what is overdue.
const today = useState('today', () => new Date().toLocaleDateString('sv-SE'))

const problem = computed(() => {
  if (health.value?.status !== 'ok') return healthLabel(t, health.value ?? null)
  return accountsError.value || recurringError.value ? { tone: 'error' as const, text: t('contracts.failed') } : null
})

const items = computed(() => recurring.value?.items ?? [])
const dismissed = computed(() => items.value.filter(i => i.dismissed))
const money = (amount: string) => formatMoney(amount, items.value[0]?.currency ?? 'EUR', locale.value)
const totals = computed(() => [
  { key: 'income', label: t('contracts.totalIncome'), value: monthlyTotal(items.value, 'in') },
  { key: 'expenses', label: t('contracts.totalExpenses'), value: monthlyTotal(items.value, 'out') }
])
const sections = computed(() => [
  { key: 'expenses', title: t('contracts.expenses'), empty: t('contracts.noExpenses'), items: items.value.filter(i => !i.dismissed && i.direction === 'out') },
  { key: 'income', title: t('contracts.income'), empty: t('contracts.noIncome'), items: items.value.filter(i => !i.dismissed && i.direction === 'in') }
])

const accountNames = computed(() => new Map(accounts.value.map(a => [a.id, a.name])))
const names = computed(() => new Map(categories.value.map(c => [c.id, categoryName(t, c)])))
const details = (i: RecurringItemOut) => [
  (i.category_id !== null && names.value.get(i.category_id)) || t('transactions.uncategorized'),
  accountNames.value.get(i.account_id),
  t(`interval.${i.interval}`),
  t('contracts.bookings', i.count)
].join(' · ')

const busy = ref(false)
// One change can move several rows, so the list always comes from the server.
async function setDismissed(i: RecurringItemOut, value: boolean) {
  if (busy.value) return
  busy.value = true
  try {
    const { account_id, counterparty_key, direction, interval } = i
    await api.setRecurringDismissal({ account_id, counterparty_key, direction, interval, dismissed: value })
    await refresh()
  } catch (e) {
    toast.add({ title: errorDetail(e, t('contracts.saveFailed')), color: 'error' })
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UContainer class="py-10">
    <h1 class="mb-2 text-3xl font-bold">{{ t('contracts.title') }}</h1>
    <p class="mb-6 text-muted">{{ t('contracts.subtitle') }}</p>
    <UAlert v-if="problem" :color="problem.tone" :title="problem.text" />
    <p v-else-if="!accounts.length" class="text-muted">
      {{ t('overview.noAccounts') }}
      <NuxtLink to="/connections" class="text-primary underline">{{ t('overview.toConnections') }}</NuxtLink>
    </p>
    <p v-else-if="!items.length" class="text-muted">{{ t('contracts.empty') }}</p>
    <div v-else class="space-y-4">
      <dl class="grid gap-3 sm:grid-cols-2">
        <div v-for="total in totals" :key="total.key" class="rounded-lg border border-default p-4">
          <dt class="text-sm text-muted">{{ total.label }}</dt>
          <dd class="text-2xl font-semibold tabular-nums" :data-testid="`total-${total.key}`">{{ money(total.value) }}</dd>
        </div>
      </dl>

      <section v-for="section in sections" :key="section.key" class="rounded-lg border border-default p-4" :data-testid="`contracts-${section.key}`">
        <h2 class="mb-2 font-semibold">{{ section.title }}</h2>
        <p v-if="!section.items.length" class="text-sm text-muted">{{ section.empty }}</p>
        <ul v-else class="divide-y divide-default">
          <!-- Two contracts can share every identifying field, hence the index as key. -->
          <li v-for="(item, index) in section.items" :key="index" class="py-3 text-sm" data-testid="contract-row">
            <div class="flex items-start justify-between gap-3">
              <NuxtLink :to="contractLink(item)" class="min-w-0 break-words font-semibold text-primary hover:underline">{{ item.name }}</NuxtLink>
              <span class="whitespace-nowrap font-semibold tabular-nums">{{ money(item.amount) }}</span>
            </div>
            <p v-if="item.interval !== 'monthly'" class="text-right text-muted tabular-nums">
              {{ t('contracts.perMonth', { amount: money(item.monthly_amount) }) }}
            </p>
            <p class="break-words text-muted">{{ details(item) }}</p>
            <div class="flex items-center justify-between gap-3">
              <span>{{ t(item.next_date < today ? 'contracts.dueSince' : 'contracts.next', { date: formatBalanceDate(item.next_date, locale) }) }}</span>
              <UButton
                color="neutral"
                variant="ghost"
                size="sm"
                :disabled="busy"
                :aria-label="`${t('contracts.dismiss')}: ${item.name}`"
                @click="setDismissed(item, true)"
              >
                {{ t('contracts.dismiss') }}
              </UButton>
            </div>
          </li>
        </ul>
      </section>

      <details v-if="dismissed.length" class="rounded-lg border border-default p-4" data-testid="contracts-dismissed">
        <summary class="cursor-pointer font-semibold">{{ t('contracts.dismissed', { n: dismissed.length }) }}</summary>
        <ul class="mt-2 divide-y divide-default">
          <li v-for="(item, index) in dismissed" :key="index" class="flex items-center justify-between gap-3 py-2 text-sm">
            <span class="min-w-0 break-words">
              <NuxtLink :to="contractLink(item)" class="text-primary hover:underline">{{ item.name }}</NuxtLink>
              <span class="block text-muted">{{ money(item.amount) }} · {{ details(item) }}</span>
            </span>
            <UButton
              color="neutral"
              variant="outline"
              size="sm"
              :disabled="busy"
              :aria-label="`${t('contracts.restore')}: ${item.name}`"
              @click="setDismissed(item, false)"
            >
              {{ t('contracts.restore') }}
            </UButton>
          </li>
        </ul>
      </details>
    </div>
  </UContainer>
</template>
