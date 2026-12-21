<script setup lang="ts">
const { t, locale } = useI18n()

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
const accountNames = computed(() => new Map(accounts.value.map(a => [a.id, a.name])))
const covered = computed(() => coveredAccounts(accounts.value, currency.value)
  .map(a => a.balance === null ? `${a.name} (${t('account.noBalance')})` : a.name)
  .join(', '))
</script>

<template>
  <UContainer class="py-10">
    <h1 class="mb-6 text-3xl font-bold">{{ t('forecast.title') }}</h1>
    <UAlert v-if="problem" :color="problem.tone" :title="problem.text" />
    <p v-else-if="!accounts.length" class="text-muted">
      {{ t('overview.noAccounts') }}
      <NuxtLink to="/connections" class="text-primary underline">{{ t('overview.toConnections') }}</NuxtLink>
    </p>
    <p v-else-if="!known" class="text-muted">{{ t('overview.noBalance') }}</p>
    <div v-else-if="forecast" class="space-y-4">
      <p v-if="forecast.other_currencies.length" class="text-sm text-muted">
        {{ t('overview.otherCurrencies', { currency, others: forecast.other_currencies.join(', ') }) }}
      </p>
      <UAlert v-if="negative" color="warning" variant="subtle" :title="negative" data-testid="negative-warning" />
      <UAlert v-if="!forecast.enough_history" color="neutral" variant="subtle" :title="t('forecast.incomplete')" />

      <dl class="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <div v-for="(tile, i) in tiles" :key="tile.key" class="rounded-lg border border-default p-4" :class="{ 'col-span-2 lg:col-span-1': i === 0 }">
          <dt class="text-sm text-muted">{{ tile.label }}</dt>
          <dd class="text-xl font-semibold tabular-nums" :data-testid="i ? 'month-end' : 'start-balance'">{{ money(tile.value) }}</dd>
        </div>
      </dl>

      <section class="rounded-lg border border-default p-4">
        <h2 class="mb-4 font-semibold">{{ t('forecast.chart') }}</h2>
        <BalanceChart :points="forecast.points" :currency="currency" :label="t('forecast.chart')" />
      </section>

      <section class="rounded-lg border border-default p-4">
        <h2 class="mb-2 font-semibold">{{ t('forecast.upcoming') }}</h2>
        <p v-if="!forecast.upcoming.length" class="text-sm text-muted">{{ t('forecast.noUpcoming') }}</p>
        <ul v-else class="divide-y divide-default">
          <li v-for="(u, i) in forecast.upcoming" :key="i" class="flex items-baseline gap-3 py-2 text-sm" data-testid="upcoming-row">
            <span class="whitespace-nowrap text-muted tabular-nums">{{ formatBalanceDate(u.date, locale) }}</span>
            <span class="min-w-0 flex-1 break-words">
              {{ u.name }}
              <span class="block text-muted">{{ accountNames.get(u.account_id) }}</span>
            </span>
            <span class="whitespace-nowrap font-semibold tabular-nums">{{ money(u.amount) }}</span>
          </li>
        </ul>
      </section>

      <section class="space-y-2 rounded-lg border border-default p-4 text-sm">
        <h2 class="text-base font-semibold">{{ t('forecast.how') }}</h2>
        <p>{{ t('forecast.howStart', { accounts: covered }) }}</p>
        <p>{{ t('forecast.howRecurring') }}</p>
        <p data-testid="everyday">{{ t('forecast.howEveryday', { amount: money(forecast.everyday_per_day) }) }}</p>
        <NuxtLink to="/contracts" class="text-primary underline">{{ t('forecast.contracts') }}</NuxtLink>
      </section>
    </div>
  </UContainer>
</template>
