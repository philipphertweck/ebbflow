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
  const money = (amount: string) => formatMoney(amount, f.currency, locale.value)
  const end = f.month_ends[0]!.balance
  const change = formatGain(sumMoney([end, negate(f.start_balance)]), f.currency, locale.value)
  return {
    value: money(end),
    note: [
      t('dashboard.monthEndNote', { today: money(f.start_balance), change }),
      t('dashboard.monthEndScope'),
      f.enough_history ? '' : t('forecast.incomplete')
    ].filter(Boolean).join(' ')
  }
})
</script>

<template>
  <Tile v-if="tile" :title="t('dashboard.block.month_end')" :value="tile.value" :note="tile.note" tone="blue" large to="/forecast" data-testid="month-end-forecast" />
  <DashboardEmpty
    v-else
    :title="t('dashboard.block.month_end')"
    :failed="!!error"
    :keys="['dash-forecast', 'dash-accounts']"
    :text="forecast ? t('overview.noBalance') : undefined"
    :link="forecast ? { to: '/connections', text: t('overview.toConnections') } : undefined"
  />
</template>
