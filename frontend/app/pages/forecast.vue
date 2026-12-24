<script setup lang="ts">
const { t, locale } = useI18n()
useHead({ title: () => t('forecast.title') })

const { health } = await useHealth()
const { data: accounts, error: accountsError } = await useFetch<AccountOut[]>('/api/accounts', { default: () => [] })
const { data: forecast, error: forecastError } = await useFetch<ForecastOut>('/api/forecast')

const problem = computed(() => {
  if (health.value?.status !== 'ok') return healthLabel(t, health.value ?? null)
  return accountsError.value || forecastError.value ? { tone: 'error' as const, text: t('forecast.failed') } : null
})

const currency = computed(() => forecast.value?.currency ?? 'EUR')
const money = (amount: string) => formatMoney(amount, currency.value, locale.value)
const known = computed(() => hasCoveredBalance(accounts.value, currency.value))
const negative = computed(() => {
  const points = forecast.value?.points ?? []
  const first = firstNegative(points)
  if (!first) return null
  return first === points[0]
    ? t('forecast.alreadyNegative')
    : t('forecast.negative', { date: formatBalanceDate(first.date, locale.value) })
})
const tiles = computed(() => forecast.value
  ? [
      { key: 'today', label: t('forecast.today'), value: forecast.value.start_balance },
      ...forecast.value.month_ends.map(m => ({
        key: m.month,
        label: t('forecast.monthEnd', { month: formatMonth(m.month, locale.value, 'long') }),
        value: m.balance
      }))
    ]
  : [])
const lowest = computed(() => {
  const low = lowestPoint(forecast.value?.points ?? [])
  return low && {
    mark: { date: low.date, label: `${formatDayMonth(low.date, locale.value)} ${money(low.balance)}`, below: true },
    text: t('forecast.lowest', { amount: money(low.balance), date: formatBalanceDate(low.date, locale.value) })
  }
})
const rows = computed(() => forecast.value ? boardRows(forecast.value, accounts.value) : [])
const covered = computed(() => coveredAccounts(accounts.value, currency.value)
  .map(a => a.balance === null ? `${a.name} (${t('account.noBalance')})` : a.name)
  .join(', '))
</script>

<template>
  <div>
    <PageHeader :title="t('forecast.title')" />
    <UAlert v-if="problem" :color="problem.tone" :title="problem.text" />
    <p v-else-if="!accounts.length" class="text-muted">
      {{ t('overview.noAccounts') }}
      <NuxtLink to="/connections" class="text-primary underline">{{ t('overview.toConnections') }}</NuxtLink>
    </p>
    <p v-else-if="!known" class="text-muted">
      {{ t('overview.noBalance') }}
      <NuxtLink to="/connections" class="text-primary underline">{{ t('overview.toConnections') }}</NuxtLink>
    </p>
    <div v-else-if="forecast" class="space-y-2.5 sm:space-y-4">
      <p v-if="forecast.other_currencies.length" class="text-sm text-muted">
        {{ t('overview.otherCurrencies', { currency, others: forecast.other_currencies.join(', ') }) }}
      </p>
      <UAlert v-if="negative" color="warning" :title="negative" data-testid="negative-warning" />
      <UAlert v-if="!forecast.enough_history" color="neutral" :title="t('forecast.incomplete')" />

      <!-- Five in a row only from 1280px: below, a tile is too narrow for its amount. -->
      <div class="grid grid-cols-2 gap-2.5 sm:gap-4 lg:grid-cols-3 xl:grid-cols-5">
        <Tile
          v-for="(tile, i) in tiles"
          :key="tile.key"
          :title="tile.label"
          :value="money(tile.value)"
          :value-id="i ? 'month-end' : 'start-balance'"
          :tone="i ? 'sky' : 'blue'"
          :class="{ 'col-span-2 xl:col-span-1': i === 0 }"
        />
      </div>

      <Block :title="t('forecast.chart')">
        <BalanceChart
          class="pt-4"
          :points="forecast.points"
          :currency="currency"
          :label="t('forecast.chart')"
          :estimated-from="forecast.points[0]?.date"
          :marks="lowest ? [lowest.mark] : []"
        />
        <p v-if="lowest" class="mt-2" data-testid="lowest">{{ lowest.text }}</p>
        <p class="text-sm text-muted">{{ t('forecast.dashed') }}</p>
      </Block>

      <Block flush :title="t('forecast.upcoming')">
        <p v-if="!rows.length" class="px-4 pb-4 text-muted sm:px-[22px]">{{ t('forecast.noUpcoming') }}</p>
        <PaymentsBoard v-else :rows="rows" :currency="currency" />
      </Block>

      <Block :title="t('forecast.how')">
        <div class="max-w-[70ch] space-y-2">
          <p>{{ t('forecast.howStart', { accounts: covered }) }}</p>
          <p>{{ t('forecast.howRecurring') }}</p>
          <p data-testid="everyday">{{ t('forecast.howEveryday', { amount: money(forecast.everyday_per_day) }) }}</p>
          <NuxtLink to="/contracts" class="inline-flex min-h-11 items-center font-bold text-link hover:underline">{{ t('forecast.contracts') }}</NuxtLink>
        </div>
      </Block>
    </div>
  </div>
</template>
