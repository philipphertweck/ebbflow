<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import DashboardEmpty from './Empty.vue'

defineProps<BlockProps>()
const { t, locale } = useI18n()
const { data: balances, error } = useDashBalances()

const PERIODS = [{ days: 92, label: 'overview.months3' }, { days: 365, label: 'overview.months12' }]
const days = ref(365)
const points = computed(() => balances.value?.points.slice(-days.value) ?? [])
const estimatedUntil = computed(() => {
  const complete = balances.value?.complete_from
  return complete && points.value[0] && complete > points.value[0].date ? complete : null
})
</script>

<template>
  <Block v-if="balances?.complete_from" class="flex flex-col" :title="t('dashboard.block.balance_history')">
    <template #actions>
      <div class="flex shrink-0 gap-1">
        <UButton
          v-for="p in PERIODS"
          :key="p.days"
          size="sm"
          color="neutral"
          :variant="days === p.days ? 'solid' : 'ghost'"
          :class="{ 'hover:bg-line': days !== p.days }"
          :aria-pressed="days === p.days"
          @click="days = p.days"
        >
          {{ t(p.label) }}
        </UButton>
      </div>
    </template>
    <BalanceChart class="flex-1" :points="points" :currency="balances.currency" :label="t('overview.balanceChart')" />
    <p v-if="estimatedUntil" class="mt-2 text-sm text-muted">
      {{ t('overview.estimated', { date: formatBalanceDate(estimatedUntil, locale) }) }}
    </p>
  </Block>
  <DashboardEmpty
    v-else
    :title="t('dashboard.block.balance_history')"
    :failed="!!error"
    :keys="['dash-balances']"
    :text="balances ? t('overview.noBalance') : undefined"
    :link="balances ? { to: '/connections', text: t('overview.toConnections') } : undefined"
  />
</template>
