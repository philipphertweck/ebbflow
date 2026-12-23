<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

// The curve runs this far beyond payday.
const AFTER_DAYS = 5
defineProps<BlockProps>()
const { t, locale } = useI18n()
const { data: past, error: pastError } = useDashCoveredBalances()
const { data: forecast, error: forecastError } = useDashForecast()
const { data: accounts } = useDashAccounts()

const known = computed(() => !!forecast.value && hasCoveredBalance(accounts.value, forecast.value.currency))
const chart = computed(() => {
  const f = forecast.value
  if (!f || !past.value || !known.value) return null
  const today = f.points[0]!.date
  const { payday, last, days } = period(f.upcoming, today)
  const low = lowestPoint(f.points.slice(0, days))!
  const money = (amount: string) => formatMoney(amount, f.currency, locale.value)
  const day = (iso: string) => formatDayMonth(iso, locale.value)
  return {
    // The forecast's first point is today, as is the past's last one.
    points: [...past.value.points, ...f.points.slice(1, days + 1 + AFTER_DAYS)],
    today,
    marks: [
      { date: today, label: t('forecast.today') },
      // Never above today's point: under it, its label cannot cover today's.
      { date: low.date, label: `${day(low.date)} ${money(low.balance)}`, below: true }
    ],
    lowest: t(payday ? 'dashboard.lowestPayday' : 'dashboard.lowestMonthEnd', {
      amount: money(low.balance), date: day(low.date), end: day(payday ?? last)
    }),
    estimatedUntil: past.value.complete_from && past.value.complete_from > past.value.points[0]!.date
      ? formatBalanceDate(past.value.complete_from, locale.value)
      : null
  }
})
</script>

<template>
  <Block v-if="chart" class="flex flex-col" :title="t('dashboard.block.balance_ahead')">
    <BalanceChart
      class="flex-1 pt-4"
      :points="chart.points"
      :currency="forecast!.currency"
      :label="t('dashboard.block.balance_ahead')"
      :estimated-from="chart.today"
      :marks="chart.marks"
    />
    <p class="mt-2" data-testid="lowest">{{ chart.lowest }}</p>
    <p class="text-sm text-muted">
      {{ t('dashboard.aheadNote') }}
      <template v-if="!forecast!.enough_history">{{ t('forecast.incomplete') }}</template>
      <template v-if="chart.estimatedUntil">{{ t('overview.estimated', { date: chart.estimatedUntil }) }}</template>
    </p>
  </Block>
  <DashboardEmpty
    v-else
    :title="t('dashboard.block.balance_ahead')"
    :failed="!!(pastError || forecastError)"
    :keys="['dash-balances-covered', 'dash-forecast']"
    :text="forecast && !known ? t('overview.noBalance') : undefined"
    :link="forecast && !known ? { to: '/connections', text: t('overview.toConnections') } : undefined"
  />
</template>
