<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

const props = defineProps<BlockProps>()
const { t, locale } = useI18n()
const { data: months, error } = useDashMonths()

const current = computed(() => months.value?.months.find(m => m.month === props.month))
const money = (amount: string) => formatMoney(amount, props.currency, locale.value)
</script>

<template>
  <Tile
    v-if="current"
    :title="t('dashboard.block.spent')"
    :value="money(current.expenses)"
    :note="t('dashboard.spentNote', { income: money(current.income), net: money(current.net) })"
    value-id="tile-expenses"
    icon="i-lucide-list"
    tone="orange"
    :to="{ path: '/transactions', query: monthRange(current.month) }"
    data-testid="tile-spent"
  />
  <DashboardEmpty
    v-else
    :title="t('dashboard.block.spent')"
    :failed="!!error"
    :keys="['dash-months']"
    :text="months ? t('transactions.empty') : undefined"
    :link="months ? { to: '/connections', text: t('overview.toConnections') } : undefined"
  />
</template>
