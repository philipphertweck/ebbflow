<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

defineProps<BlockProps>()
const { t, locale } = useI18n()
const { data: forecast, error } = useDashForecast()
const { data: accounts } = useDashAccounts()

const tile = computed(() => {
  const f = forecast.value
  if (!f || !hasCoveredBalance(accounts.value, f.currency)) return null
  const covered = new Set(coveredAccounts(accounts.value, f.currency).map(a => a.id))
  const result = perDay(f.points[0]!.date, f.start_balance, f.upcoming, covered)
  const money = (amount: string) => formatMoney(amount, f.currency, locale.value)
  const date = formatDayMonth(result.payday ?? result.last, locale.value)
  const until = result.payday ? 'Payday' : 'MonthEnd'
  return {
    value: money(result.amount),
    note: result.missing === null
      ? t(`dashboard.perDayUntil${until}`, { date })
      : t(`dashboard.perDayShort${until}`, { amount: money(result.missing), date })
  }
})
</script>

<template>
  <Tile
    v-if="tile"
    :title="t('dashboard.block.per_day')"
    :value="tile.value"
    :note="tile.note"
    value-id="per-day"
    icon="i-lucide-wallet"
    tone="sky"
    to="/forecast"
  />
  <DashboardEmpty
    v-else
    :title="t('dashboard.block.per_day')"
    :failed="!!error"
    :keys="['dash-forecast', 'dash-accounts']"
    :text="forecast ? t('overview.noBalance') : undefined"
    :link="forecast ? { to: '/connections', text: t('overview.toConnections') } : undefined"
  />
</template>
