<!-- eslint-disable vue/multi-word-component-names -->
<script setup lang="ts">
import type { BlockProps } from '~/utils/dashboard'
import type { components } from '~/types/api'
import DashboardEmpty from './Empty.vue'

defineProps<BlockProps>()
const { t, locale } = useI18n()
const { data, error } = useFetch<components['schemas']['PositionsOut']>('/api/positions', { key: 'dash-positions' })

// Positions carry no currency: depots are in euros.
const tile = computed(() => {
  const depots = data.value?.accounts ?? []
  if (!depots.length) return null
  const missing = depots.flatMap(d => d.positions).filter(p => p.value === null).length
  if (missing) return { value: '–', note: t('depot.incomplete', missing) }
  const gain = formatGain(sumMoney(depots.map(d => d.gain!)), 'EUR', locale.value)
  // The percentage of several depots is not the API's to give, so only one depot shows it.
  const percent = depots.length === 1 && depots[0]!.gain_percent !== null
    ? ` (${formatPercent(depots[0]!.gain_percent, locale.value)})`
    : ''
  return { value: formatMoney(sumMoney(depots.map(d => d.value!)), 'EUR', locale.value), note: `${gain}${percent}` }
})
</script>

<template>
  <Tile v-if="tile" :title="t('depot.title')" :value="tile.value" :note="tile.note" icon="i-lucide-trending-up" tone="peach" to="/depot" data-testid="tile-depot" />
  <DashboardEmpty
    v-else
    :title="t('depot.title')"
    :failed="!!error"
    :keys="['dash-positions']"
    :text="data ? t('dashboard.noDepot') : undefined"
    :link="data ? { to: '/connections', text: t('overview.toConnections') } : undefined"
  />
</template>
