<script setup lang="ts">
const { t, locale } = useI18n()
useHead({ title: () => t('contracts.title') })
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
  { key: 'expenses', label: t('contracts.totalExpenses'), value: negate(monthlyTotal(items.value, 'out')), tone: 'orange', icon: 'i-lucide-repeat' },
  { key: 'income', label: t('contracts.totalIncome'), value: monthlyTotal(items.value, 'in'), tone: 'green', icon: 'i-lucide-wallet' }
] as const)
const sections = computed(() => [
  { key: 'expenses', title: t('contracts.expenses'), empty: t('contracts.noExpenses'), items: items.value.filter(i => !i.dismissed && i.direction === 'out') },
  { key: 'income', title: t('contracts.income'), empty: t('contracts.noIncome'), items: items.value.filter(i => !i.dismissed && i.direction === 'in') }
])

const accountNames = computed(() => new Map(accounts.value.map(a => [a.id, a.name])))
const byId = computed(() => new Map(categories.value.map(c => [c.id, c])))
const category = (i: RecurringItemOut) => (i.category_id === null ? null : byId.value.get(i.category_id) ?? null)
const details = (i: RecurringItemOut) => [
  accountNames.value.get(i.account_id),
  t(`interval.${i.interval}`),
  t('contracts.bookings', i.count)
].join(' · ')

const amount = (i: RecurringItemOut) => formatGain(i.amount, i.currency, locale.value)
const perMonth = (i: RecurringItemOut) => formatGain(i.monthly_amount, i.currency, locale.value)
const due = (i: RecurringItemOut) =>
  t(i.next_date < today.value ? 'contracts.dueSince' : 'contracts.next', { date: formatBalanceDate(i.next_date, locale.value) })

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
const menu = (i: RecurringItemOut) => [
  { label: t('contracts.dismiss'), icon: 'i-lucide-eye-off', onSelect: () => setDismissed(i, true) }
]
</script>

<template>
  <div>
    <PageHeader :title="t('contracts.title')" />
    <p class="mb-4 text-muted">{{ t('contracts.subtitle') }}</p>
    <UAlert v-if="problem" :color="problem.tone" :title="problem.text" />
    <p v-else-if="!accounts.length" class="text-muted">
      {{ t('overview.noAccounts') }}
      <NuxtLink to="/connections" class="text-link underline">{{ t('overview.toConnections') }}</NuxtLink>
    </p>
    <p v-else-if="!items.length" class="text-muted">{{ t('contracts.empty') }}</p>
    <div v-else class="space-y-2.5 sm:space-y-4">
      <div class="grid grid-cols-2 gap-2.5 sm:gap-4">
        <Tile
          v-for="total in totals"
          :key="total.key"
          :title="total.label"
          :value="money(total.value)"
          :tone="total.tone"
          :icon="total.icon"
          :data-testid="`total-${total.key}`"
        />
      </div>

      <Block v-for="section in sections" :key="section.key" :title="section.title" flush :data-testid="`contracts-${section.key}`">
        <p v-if="!section.items.length" class="px-4 pb-4 text-muted sm:px-[22px]">{{ section.empty }}</p>
        <div v-else class="@container">
          <table class="w-full table-fixed text-left">
            <caption class="sr-only">{{ section.title }}</caption>
            <thead class="text-sm text-muted">
              <tr class="h-8">
                <th scope="col" class="pl-4 font-normal sm:pl-[22px]">{{ t('board.name') }}</th>
                <th scope="col" class="hidden w-[112px] font-normal @2xl:table-cell">{{ t('contracts.nextColumn') }}</th>
                <th scope="col" class="w-[104px] text-right font-normal @2xl:w-[118px]">{{ t('transactions.amount') }}</th>
                <th scope="col" class="hidden w-[112px] text-right font-normal @2xl:table-cell">{{ t('contracts.perMonthColumn') }}</th>
                <th scope="col" class="w-[48px] pr-1 sm:w-[64px] sm:pr-3"><span class="sr-only">{{ t('contracts.dismiss') }}</span></th>
              </tr>
            </thead>
            <tbody>
              <!-- Two contracts can share every identifying field, hence the index as key. -->
              <tr v-for="(item, index) in section.items" :key="index" class="border-t border-line" data-testid="contract-row">
                <th scope="row" class="py-2 pr-2 pl-4 text-left font-normal wrap-anywhere sm:pl-[22px]">
                  <NuxtLink :to="contractLink(item)" class="inline-flex items-center font-semibold hover:underline max-lg:min-h-11 @max-2xl:min-h-11">{{ item.name }}</NuxtLink>
                  <!-- Narrow: these lines run on below the amount and the menu (their column widths). -->
                  <span class="block text-sm text-muted @max-2xl:-mr-[152px] sm:@max-2xl:-mr-[168px]">
                    <span class="flex flex-wrap items-center gap-x-2">
                      <CategoryMark :category="category(item)" small />
                      <span>
                        {{ accountNames.get(item.account_id) }}
                        <span class="hidden @2xl:inline">· {{ t(`interval.${item.interval}`) }} · {{ t('contracts.bookings', item.count) }}</span>
                      </span>
                    </span>
                    <span class="block @2xl:hidden">
                      {{ t(`interval.${item.interval}`) }} · {{ due(item) }}
                      <template v-if="item.interval !== 'monthly'">· {{ t('contracts.perMonth', { amount: perMonth(item) }) }}</template>
                    </span>
                  </span>
                </th>
                <td class="hidden @2xl:table-cell">
                  {{ item.next_date < today ? due(item) : formatBalanceDate(item.next_date, locale) }}
                </td>
                <td class="text-right whitespace-nowrap @max-2xl:py-2 @max-2xl:align-top">
                  <span class="font-bold @max-2xl:block @max-2xl:leading-11" :class="{ 'text-pos': item.direction === 'in' }">{{ amount(item) }}</span>
                </td>
                <td class="hidden text-right whitespace-nowrap @2xl:table-cell">{{ perMonth(item) }}</td>
                <td class="pr-1 text-right sm:pr-3 @max-2xl:py-2 @max-2xl:align-top">
                  <RowMenu :label="t('contracts.actions', { name: item.name })" :items="menu(item)" :disabled="busy" />
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </Block>

      <details v-if="dismissed.length" class="rounded-md bg-panel px-4 py-2 sm:px-[22px]" data-testid="contracts-dismissed">
        <summary class="min-h-11 cursor-pointer content-center font-semibold">{{ t('contracts.dismissed', { n: dismissed.length }) }}</summary>
        <ul class="divide-y divide-line">
          <li v-for="(item, index) in dismissed" :key="index" class="flex items-center justify-between gap-3 py-2">
            <span class="min-w-0 break-words">
              <NuxtLink :to="contractLink(item)" class="inline-flex items-center text-link hover:underline max-lg:min-h-11">{{ item.name }}</NuxtLink>
              <span class="block text-sm text-muted">{{ amount(item) }} · {{ category(item) ? categoryName(t, category(item)!) : t('transactions.uncategorized') }} · {{ details(item) }}</span>
            </span>
            <UButton
              color="neutral"
              variant="ghost"
              class="text-link hover:bg-line"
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
  </div>
</template>
